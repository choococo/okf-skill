#!/usr/bin/env python3
"""Zero-dependency OKF v0.1 offline checker, 2D/3D graph exporter, and impact analyzer.

Uses only Python 3 standard library so `okf-skill` works immediately on any machine
even before `okf-sdk` (`okf` CLI) is installed.

Subcommands:
    lint    <root> [--stale-days 90] [--max-lines 200] [--json]
    graph   <root> [--format json|mermaid] [--output FILE] [--include-sources] [--include-journals]
    impact  <root> <node_id> [--hops 2] [--json]
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict, deque
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

WIKI_LINK_RE = re.compile(r"\[\[([^\[\]\n]+)\]\]")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE_RE = re.compile(r"`[^`]*`")
ISO_DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")

EXCLUDED_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "assets"}


def strip_code_and_fences(lines: list[str]) -> list[tuple[int, str]]:
    """Return (1-based line_no, text) excluding fenced code blocks and inline code."""
    result: list[tuple[int, str]] = []
    in_fence = False
    for idx, line in enumerate(lines, start=1):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        cleaned = INLINE_CODE_RE.sub("", line)
        result.append((idx, cleaned))
    return result


def parse_frontmatter(text: str) -> tuple[dict[str, Any] | None, int]:
    """Minimal stdlib YAML frontmatter parser for OKF v0.1 files.

    Returns (frontmatter_dict_or_None, body_start_line_1based).
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None, 1

    end_idx = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end_idx = i
            break
    if end_idx is None:
        return None, 1

    fm: dict[str, Any] = {}
    current_key: str | None = None

    for raw in lines[1:end_idx]:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if raw.startswith((" ", "\t")) or stripped.startswith("- "):
            if current_key is None:
                continue
            item = stripped[2:].strip() if stripped.startswith("- ") else stripped
            if item.startswith("source:"):
                item = item.split(":", 1)[1].strip()
            item = _unquote(item)
            if not isinstance(fm.get(current_key), list):
                fm[current_key] = []
            if item:
                fm[current_key].append(item)
            continue

        if ":" in raw:
            key, val = raw.split(":", 1)
            key = key.strip()
            val = val.strip()
            current_key = key
            if val == "":
                fm[key] = []
            elif val.startswith("[") and val.endswith("]"):
                inner = val[1:-1].strip()
                fm[key] = [_unquote(x.strip()) for x in inner.split(",") if x.strip()] if inner else []
            else:
                fm[key] = _unquote(val)

    return fm, end_idx + 2


def _unquote(s: str) -> str:
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        return s[1:-1]
    return s


def normalize_node_id(root: Path, md_path: Path) -> str:
    rel = md_path.relative_to(root).as_posix()
    return rel[:-3] if rel.endswith(".md") else rel


def is_in_special_dir(node_id: str, prefix: str) -> bool:
    return node_id == prefix or node_id.startswith(f"{prefix}/")


def collect_markdown_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for p in sorted(root.rglob("*.md")):
        if any(part in EXCLUDED_DIRS for part in p.relative_to(root).parts):
            continue
        files.append(p)
    return files


def extract_wiki_links(lines: list[str], body_start: int) -> list[tuple[int, str]]:
    """Return list of (1-based line_no, raw_target_without_alias_or_anchor)."""
    body_lines = lines[body_start - 1 :]
    links: list[tuple[int, str]] = []
    for rel_lineno, cleaned in strip_code_and_fences(body_lines):
        abs_lineno = body_start - 1 + rel_lineno
        for match in WIKI_LINK_RE.finditer(cleaned):
            raw = match.group(1).strip()
            target = raw.split("|", 1)[0].split("#", 1)[0].strip()
            if target.endswith(".md"):
                target = target[:-3]
            if target:
                links.append((abs_lineno, target))
    return links


def build_repo_state(root: Path) -> dict[str, Any]:
    md_files = collect_markdown_files(root)
    nodes: dict[str, dict[str, Any]] = {}
    short_name_map: dict[str, list[str]] = defaultdict(list)

    for path in md_files:
        node_id = normalize_node_id(root, path)
        text = path.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        fm, body_start = parse_frontmatter(text)
        links = extract_wiki_links(lines, body_start)

        stem = Path(node_id).name
        if stem != "index":
            short_name_map[stem].append(node_id)

        parts = node_id.split("/")
        group = "/".join(parts[:-1]) if len(parts) > 1 else "root"

        nodes[node_id] = {
            "id": node_id,
            "path": path.relative_to(root).as_posix(),
            "frontmatter": fm,
            "line_count": len(lines),
            "raw_links": links,
            "group": group,
            "is_index": stem == "index",
            "is_source": is_in_special_dir(node_id, "sources"),
            "is_journal": is_in_special_dir(node_id, "journals"),
        }

    return {"root": root, "nodes": nodes, "short_name_map": short_name_map}


def resolve_link(
    target: str,
    nodes: dict[str, dict[str, Any]],
    short_name_map: dict[str, list[str]],
) -> tuple[str, list[str]]:
    """Resolve a wiki-link target.

    Returns (status, matches) where status is 'ok', 'broken', or 'ambiguous'.
    """
    normalized = target.strip("/")
    if normalized in nodes:
        return "ok", [normalized]
    if f"{normalized}/index" in nodes:
        return "ok", [f"{normalized}/index"]
    if "/" not in normalized and normalized in short_name_map:
        candidates = short_name_map[normalized]
        if len(candidates) == 1:
            return "ok", candidates
        return "ambiguous", candidates
    return "broken", []


def cmd_lint(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    if not root.exists():
        print(f"Error: directory not found: {root}", file=sys.stderr)
        return 2

    state = build_repo_state(root)
    nodes = state["nodes"]
    short_name_map = state["short_name_map"]

    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    in_degree: dict[str, int] = defaultdict(int)
    today = date.today()

    for node_id, info in nodes.items():
        path = info["path"]
        fm = info["frontmatter"]

        if fm is None:
            errors.append({"file": path, "line": 1, "code": "missing_frontmatter", "message": "Missing YAML frontmatter block"})
        else:
            if not fm.get("type"):
                errors.append({"file": path, "line": 1, "code": "missing_type", "message": "Missing required frontmatter field: `type`"})
            for rec in ("id", "title", "updated_at"):
                if not fm.get(rec):
                    warnings.append({"file": path, "line": 1, "code": f"missing_{rec}", "message": f"Missing recommended frontmatter field: `{rec}`"})
            updated_raw = str(fm.get("updated_at", "") or "")
            m = ISO_DATE_RE.match(updated_raw)
            if m and args.stale_days > 0:
                try:
                    updated_dt = date.fromisoformat(m.group(1))
                    age = (today - updated_dt).days
                    if age > args.stale_days:
                        warnings.append({
                            "file": path,
                            "line": 1,
                            "code": "stale_document",
                            "message": f"`updated_at` ({m.group(1)}) is {age} days old (> {args.stale_days}d)",
                        })
                except ValueError:
                    warnings.append({"file": path, "line": 1, "code": "invalid_date", "message": f"Invalid `updated_at` date: {updated_raw}"})

        limit = 100 if info["is_index"] else args.max_lines
        if not info["is_source"] and not info["is_journal"] and info["line_count"] > limit:
            warnings.append({
                "file": path,
                "line": info["line_count"],
                "code": "oversized_file",
                "message": f"File has {info['line_count']} lines (recommended <= {limit})",
            })

        for lineno, target in info["raw_links"]:
            status, matches = resolve_link(target, nodes, short_name_map)
            if status == "ok":
                in_degree[matches[0]] += 1
            elif status == "ambiguous":
                errors.append({
                    "file": path,
                    "line": lineno,
                    "code": "ambiguous_link",
                    "message": f"Ambiguous short link `[[{target}]]` matches multiple files: {', '.join(matches)}",
                })
            else:
                errors.append({
                    "file": path,
                    "line": lineno,
                    "code": "broken_link",
                    "message": f"Broken link `[[{target}]]` does not resolve to any file",
                })

    for node_id, info in nodes.items():
        if info["is_source"] or info["is_journal"] or node_id == "index":
            continue
        if in_degree[node_id] == 0:
            warnings.append({
                "file": info["path"],
                "line": 1,
                "code": "orphan_node",
                "message": "Orphan file: not referenced by any `index.md` or peer concept",
            })

    report = {
        "root": str(root),
        "files_checked": len(nodes),
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"OKF Lint: {root} ({len(nodes)} files checked)")
        if errors:
            print(f"\nErrors ({len(errors)}):")
            for e in errors:
                print(f"  [ERROR] {e['file']}:{e['line']} ({e['code']}) {e['message']}")
        if warnings:
            print(f"\nWarnings ({len(warnings)}):")
            for w in warnings:
                print(f"  [WARN]  {w['file']}:{w['line']} ({w['code']}) {w['message']}")
        if not errors and not warnings:
            print("All checks passed with 0 errors and 0 warnings.")

    return 1 if errors else 0


def build_graph_data(
    root: Path,
    include_sources: bool = False,
    include_journals: bool = False,
) -> dict[str, Any]:
    state = build_repo_state(root)
    nodes = state["nodes"]
    short_name_map = state["short_name_map"]

    included_ids = {
        nid
        for nid, info in nodes.items()
        if (include_sources or not info["is_source"]) and (include_journals or not info["is_journal"])
    }

    edges: list[dict[str, Any]] = []
    seen_edges: set[tuple[str, str, str]] = set()
    in_deg: dict[str, int] = defaultdict(int)
    out_deg: dict[str, int] = defaultdict(int)
    broken_links = 0

    def add_edge(src: str, dst: str, relation: str, weight: float) -> None:
        if src == dst or src not in included_ids or dst not in included_ids:
            return
        key = (src, dst, relation)
        if key in seen_edges:
            return
        seen_edges.add(key)
        edges.append({"source": src, "target": dst, "relation": relation, "weight": weight})
        out_deg[src] += 1
        in_deg[dst] += 1

    for nid in sorted(included_ids):
        info = nodes[nid]
        # 1. Explicit wiki-links
        for _, target in info["raw_links"]:
            status, matches = resolve_link(target, nodes, short_name_map)
            if status == "ok":
                add_edge(nid, matches[0], "link", 1)
            else:
                broken_links += 1

        # 2. Directory hierarchy edges (parent index -> child)
        if nid != "index":
            parts = nid.split("/")
            parent_index = f"{'/'.join(parts[:-1])}/index" if len(parts) > 1 and not info["is_index"] else (
                f"{'/'.join(parts[:-2])}/index" if len(parts) > 2 else "index"
            )
            if parent_index in included_ids and parent_index != nid:
                add_edge(parent_index, nid, "hierarchy", 0.5)

        # 3. Citations referencing internal nodes
        fm = info["frontmatter"] or {}
        citations = fm.get("citations") or []
        if isinstance(citations, list):
            for cit in citations:
                for m in WIKI_LINK_RE.finditer(str(cit)):
                    status, matches = resolve_link(m.group(1), nodes, short_name_map)
                    if status == "ok":
                        add_edge(nid, matches[0], "citation", 0.5)

    graph_nodes: list[dict[str, Any]] = []
    orphan_count = 0
    for nid in sorted(included_ids):
        info = nodes[nid]
        fm = info["frontmatter"] or {}
        ind = in_deg[nid]
        outd = out_deg[nid]
        if nid != "index" and ind == 0 and not info["is_source"] and not info["is_journal"]:
            orphan_count += 1
        graph_nodes.append({
            "id": nid,
            "label": str(fm.get("title") or Path(nid).name),
            "type": str(fm.get("type") or "unknown"),
            "group": info["group"],
            "path": info["path"],
            "owner": str(fm.get("owner") or ""),
            "updated_at": str(fm.get("updated_at") or ""),
            "tags": fm.get("tags") if isinstance(fm.get("tags"), list) else [],
            "in_degree": ind,
            "out_degree": outd,
            "val": max(1, ind + outd),
        })

    return {
        "schema_version": "0.1.0",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "root": root.name,
        "stats": {
            "node_count": len(graph_nodes),
            "edge_count": len(edges),
            "orphan_count": orphan_count,
            "broken_link_count": broken_links,
        },
        "nodes": graph_nodes,
        "links": edges,
    }


def render_mermaid(graph: dict[str, Any]) -> str:
    def safe_id(nid: str) -> str:
        return "n_" + re.sub(r"[^a-zA-Z0-9_]", "_", nid)

    lines = ["flowchart LR"]
    for n in graph["nodes"]:
        label = n["label"].replace('"', "'")
        lines.append(f'  {safe_id(n["id"])}["{label}"]')
    for e in graph["links"]:
        arrow = "-->" if e["relation"] == "link" else "-.->"
        lines.append(f'  {safe_id(e["source"])} {arrow} {safe_id(e["target"])}')
    return "\n".join(lines)


def cmd_graph(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    if not root.exists():
        print(f"Error: directory not found: {root}", file=sys.stderr)
        return 2

    graph = build_graph_data(
        root,
        include_sources=args.include_sources,
        include_journals=args.include_journals,
    )

    output_text = (
        render_mermaid(graph)
        if args.format == "mermaid"
        else json.dumps(graph, ensure_ascii=False, indent=2)
    )

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(output_text + "\n", encoding="utf-8")
        print(f"Exported {args.format} graph ({graph['stats']['node_count']} nodes, {graph['stats']['edge_count']} edges) -> {out_path}")
    else:
        print(output_text)
    return 0


def cmd_impact(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    if not root.exists():
        print(f"Error: directory not found: {root}", file=sys.stderr)
        return 2

    graph = build_graph_data(root, include_sources=True, include_journals=False)
    node_map = {n["id"]: n for n in graph["nodes"]}
    target_id = args.node_id.strip("/")
    if target_id.endswith(".md"):
        target_id = target_id[:-3]

    if target_id not in node_map:
        print(f"Error: node not found: {target_id}", file=sys.stderr)
        return 2

    # Reverse adjacency: who links to / cites `target`
    reverse_adj: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for e in graph["links"]:
        if e["relation"] in ("link", "citation"):
            reverse_adj[e["target"]].append((e["source"], e["relation"]))

    visited = {target_id}
    queue: deque[tuple[str, int]] = deque([(target_id, 0)])
    impacted: list[dict[str, Any]] = []

    while queue:
        curr, depth = queue.popleft()
        if depth >= args.hops:
            continue
        for dependent, rel in reverse_adj.get(curr, []):
            if dependent in visited:
                continue
            visited.add(dependent)
            n = node_map[dependent]
            impacted.append({
                "id": dependent,
                "hop": depth + 1,
                "relation": rel,
                "path": n["path"],
                "owner": n["owner"],
                "label": n["label"],
            })
            queue.append((dependent, depth + 1))

    result = {
        "target": target_id,
        "hops": args.hops,
        "impacted_count": len(impacted),
        "impacted": impacted,
    }

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"Impact analysis for `{target_id}` (max {args.hops} hops): {len(impacted)} dependent(s)")
        for item in impacted:
            owner = f" (owner: {item['owner']})" if item["owner"] else ""
            print(f"  [hop {item['hop']}] {item['id']} — {item['path']}{owner}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="okf_check.py", description="OKF v0.1 offline checker & graph tool")
    sub = parser.add_subparsers(dest="command", required=True)

    p_lint = sub.add_parser("lint", help="Audit OKF repository health")
    p_lint.add_argument("root", help="Path to OKF repository root")
    p_lint.add_argument("--stale-days", type=int, default=90, help="Warn if updated_at is older than N days (default: 90)")
    p_lint.add_argument("--max-lines", type=int, default=200, help="Recommended max lines per concept file (default: 200)")
    p_lint.add_argument("--json", action="store_true", help="Output JSON report")
    p_lint.set_defaults(func=cmd_lint)

    p_graph = sub.add_parser("graph", help="Export 2D/3D Graph JSON or Mermaid diagram")
    p_graph.add_argument("root", help="Path to OKF repository root")
    p_graph.add_argument("--format", choices=["json", "mermaid"], default="json")
    p_graph.add_argument("--output", "-o", help="Write output to file")
    p_graph.add_argument("--include-sources", action="store_true", help="Include sources/ directory")
    p_graph.add_argument("--include-journals", action="store_true", help="Include journals/ directory")
    p_graph.set_defaults(func=cmd_graph)

    p_impact = sub.add_parser("impact", help="Analyze N-hop backlink blast radius for a node")
    p_impact.add_argument("root", help="Path to OKF repository root")
    p_impact.add_argument("node_id", help="Node ID (e.g. analytics/tables/customers)")
    p_impact.add_argument("--hops", type=int, default=2, help="Max traversal depth (default: 2)")
    p_impact.add_argument("--json", action="store_true", help="Output JSON report")
    p_impact.set_defaults(func=cmd_impact)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
