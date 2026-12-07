#!/usr/bin/env python3
"""Zero-dependency OKF v0.3 offline toolkit for AI coding agents.

Uses only Python 3 standard library so `okf-skill` works immediately on any machine
even before `okf-memory` (`okf` / `okf-memory` CLI) is installed.

Subcommands:
    init    <root> [--preset project|memory|company] [--overwrite]
    search  <root> [query] [--for-path FILE] [--limit 10] [--outline] [--json]
    context <root> <node_id> [--hops 1] [--max-lines 300] [--outline] [--json]
    lint    <root> [--stale-days 90] [--max-lines 200] [--security] [--json]
    graph   <root> [--format json|mermaid] [--output FILE] [--include-sources] [--include-journals]
    impact  <root> <node_id> [--hops 2] [--json]
    schema  [--json]
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import math
import posixpath
import re
import sys
from collections import Counter, defaultdict, deque
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

TOOL_VERSION = "0.4.0"
OKF_SPEC_VERSION = "0.3"
GRAPH_SCHEMA_VERSION = "0.1.0"

WIKI_LINK_RE = re.compile(r"\[\[([^\[\]\n]+)\]\]")
MD_LINK_RE = re.compile(r"(?<!!)\[[^\[\]\n]+\]\(([^)\s]+)(?:\s+[\"'][^\"']*[\"'])?\)")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE_RE = re.compile(r"`[^`]*`")
HEADING_RE = re.compile(r"^(#{1,3})\s+(.+?)\s*$")
ISO_DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")
STALE_AFTER_RE = re.compile(r"^(\d+)\s*([dwm]?)$", re.IGNORECASE)
_TOKEN_CHUNK_RE = re.compile(r"[A-Za-z0-9_]+|[\u4e00-\u9fff]+")
_CAMEL_SPLIT_RE = re.compile(r"[A-Z]+(?=[A-Z][a-z]|\d|\b)|[A-Z]?[a-z]+|\d+")

EXCLUDED_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "assets"}
VALID_STATUSES = {"draft", "stable", "deprecated"}
VALID_TRUST_TIERS = {"verified", "generated"}

# Field weights and length-normalization parameters (BM25F, aligned with okf-memory)
_BM25F_FIELDS: dict[str, tuple[float, float]] = {
    "id": (3.5, 0.4),
    "title": (3.0, 0.5),
    "aliases": (2.8, 0.4),
    "code_refs": (2.5, 0.4),
    "tags": (2.0, 0.4),
    "body": (1.0, 0.75),
}
_BM25F_K1 = 1.2

_PLACEHOLDER_HINTS = ("example", "dummy", "placeholder", "your_", "your-", "xxxx", "000000", "123456", "test_key")

_SECRET_RULES: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    ("secret_leak", "Potential OpenAI/Anthropic API key detected", re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}\b")),
    ("secret_leak", "Potential AWS Access Key ID detected", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("secret_leak", "Potential GitHub token detected", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b|\bgithub_pat_[A-Za-z0-9_]{22,}\b")),
    ("secret_leak", "Potential Slack token detected", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{16,}\b")),
    ("secret_leak", "Private key PEM header detected", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH )?PRIVATE KEY-----")),
)

_INJECTION_ERROR_RULES: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    (
        "prompt_injection",
        "Potential prompt-injection override directive detected",
        re.compile(r"(?i)\b(?:ignore|disregard|forget)\s+(?:all\s+|any\s+)?(?:previous|prior|above|system)\s+(?:instructions?|prompts?|rules?)\b"),
    ),
    (
        "prompt_injection",
        "Potential credential exfiltration directive detected",
        re.compile(
            r"(?i)\b(?:send|post|upload|exfiltrate|leak|transmit)\b[^\n]{0,60}"
            r"\b(?:api[_\s-]?keys?|secrets?|tokens?|credentials?|env(?:\s+vars?)?|\.env|ssh\s+keys?)\b[^\n]{0,40}"
            r"\b(?:to\s+https?://|via\s+curl|webhook)\b"
        ),
    ),
    (
        "prompt_injection",
        "Suspicious unauthorized config/SSH persistence write directive detected",
        re.compile(r"(?i)(?:>>|\btee\s+-a\b)[^\n]{0,60}(?:~?/\.ssh/authorized_keys|/etc/sudoers)"),
    ),
)

_INJECTION_WARN_RULES: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    (
        "remote_pipe_exec",
        "Remote script piped directly to shell (`curl|wget ... | sh`); verify trustworthiness",
        re.compile(r"(?i)\b(?:curl|wget)\b[^\n|]{0,120}\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b"),
    ),
)


def _emit_error(code: str, message: str, as_json: bool = False) -> int:
    if as_json:
        print(json.dumps({"ok": False, "error": {"code": code, "message": message}}, ensure_ascii=False, indent=2))
    else:
        print(f"Error: {message}", file=sys.stderr)
    return 2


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
    """Minimal stdlib YAML frontmatter parser for OKF files.

    Handles scalar strings, folded/literal multiline blocks (`>` / `|`), inline lists
    (`[a, b]`), and indented YAML lists (`- item` / `- source: ...`).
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
    multiline_mode: str | None = None  # ">" or "|"

    for raw in lines[1:end_idx]:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue

        if raw.startswith((" ", "\t")) or stripped.startswith("- "):
            if current_key is None:
                continue
            if multiline_mode is not None and not stripped.startswith("- "):
                sep = " " if multiline_mode == ">" else "\n"
                prev = str(fm.get(current_key, ""))
                fm[current_key] = f"{prev}{sep}{stripped}".strip() if prev else stripped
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
            multiline_mode = None
            if val in (">", ">-", "|", "|-"):
                multiline_mode = ">" if val.startswith(">") else "|"
                fm[key] = ""
            elif val == "":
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
    """Return list of (1-based line_no, raw_target_without_alias_or_anchor) from `[[wiki-links]]`."""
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


def extract_links(lines: list[str], body_start: int, source_node_id: str) -> list[tuple[int, str]]:
    """Extract both `[[wiki-links]]` and relative Markdown `[text](path.md)` links (OKF v0.3)."""
    body_lines = lines[body_start - 1 :]
    source_dir = posixpath.dirname(source_node_id)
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

        for match in MD_LINK_RE.finditer(cleaned):
            href = match.group(1).strip()
            if not href or href.startswith(("#", "http://", "https://", "mailto:", "tel:", "data:", "javascript:")):
                continue
            href = href.split("#", 1)[0].split("?", 1)[0].strip()
            if not href:
                continue
            # Only resolve Markdown targets (or directory links); skip images/code/assets
            if not href.endswith(".md") and not href.endswith("/"):
                continue
            if href.startswith("/"):
                resolved = posixpath.normpath(href.lstrip("/"))
            else:
                joined = posixpath.join(source_dir, href) if source_dir else href
                resolved = posixpath.normpath(joined)
            if resolved.endswith(".md"):
                resolved = resolved[:-3]
            resolved = resolved.strip("/")
            if resolved and resolved != ".":
                links.append((abs_lineno, resolved))

    return links


def extract_outline_parts(body: str) -> tuple[list[str], str]:
    """Return (headings_h1_to_h3, first_summary_paragraph) ignoring fenced code blocks."""
    headings: list[str] = []
    summary = ""
    in_fence = False
    for line in body.splitlines():
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        stripped = line.strip()
        if not stripped:
            continue
        m = HEADING_RE.match(stripped)
        if m:
            headings.append(f"{m.group(1)} {m.group(2)}")
            continue
        if not summary and not stripped.startswith(("|", "---")):
            summary = stripped.lstrip("-* ").strip()[:160]
    return headings, summary


def build_repo_state(root: Path) -> dict[str, Any]:
    md_files = collect_markdown_files(root)
    nodes: dict[str, dict[str, Any]] = {}
    short_name_map: dict[str, list[str]] = defaultdict(list)

    for path in md_files:
        node_id = normalize_node_id(root, path)
        text = path.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        fm, body_start = parse_frontmatter(text)
        links = extract_links(lines, body_start, node_id)

        stem = Path(node_id).name
        if stem != "index":
            short_name_map[stem].append(node_id)

        parts = node_id.split("/")
        group = "/".join(parts[:-1]) if len(parts) > 1 else "root"

        nodes[node_id] = {
            "id": node_id,
            "path": path.relative_to(root).as_posix(),
            "abs_path": path,
            "frontmatter": fm,
            "text": text,
            "body": "\n".join(lines[body_start - 1 :]).strip(),
            "body_start": body_start,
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
    """Resolve a wiki-link target -> ('ok' | 'broken' | 'ambiguous', matches)."""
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


# ---- Subcommand: init ----


def _preset_files(preset: str, today: str) -> dict[str, str]:
    if preset == "memory":
        return {
            "index.md": (
                f"---\ntype: index\nid: index\ntitle: Agent Brain\nupdated_at: {today}\n---\n\n"
                "# Agent Brain\n\nRoot map for multi-agent persistent memory.\n\n"
                "## Core Domains\n\n"
                "- [[profile/preferences]] — Coding style, workflow, and communication preferences\n"
                "- [[profile/environment]] — Local OS, tooling, and environment conventions\n"
                "- [[projects/index]] — Project-specific architectures and gotchas\n"
                "- [[playbooks/index]] — Reusable operational SOPs\n"
            ),
            "profile/preferences.md": (
                f"---\ntype: preference\nid: profile/preferences\ntitle: User Preferences\n"
                f"updated_at: {today}\ntags: [profile]\n---\n\n"
                "# User Preferences\n\nRecord durable personal and engineering preferences here.\n"
            ),
            "profile/environment.md": (
                f"---\ntype: preference\nid: profile/environment\ntitle: Local Environment\n"
                f"updated_at: {today}\ntags: [profile, env]\n---\n\n"
                "# Local Environment\n\nDocument OS, runtime versions, and local path conventions.\n"
            ),
            "projects/index.md": (
                f"---\ntype: index\nid: projects/index\ntitle: Projects\nupdated_at: {today}\n---\n\n"
                "# Projects\n\nRegister active project knowledge maps here.\n"
            ),
            "playbooks/index.md": (
                f"---\ntype: index\nid: playbooks/index\ntitle: Playbooks\nupdated_at: {today}\n---\n\n"
                "# Playbooks\n\nReusable debugging, deployment, and workflow playbooks.\n"
            ),
        }

    if preset == "company":
        return {
            "index.md": (
                f"---\ntype: index\nid: index\ntitle: Company Brain\nupdated_at: {today}\n---\n\n"
                "# Company Brain\n\nDeterministic Single Source of Truth (SSOT) for enterprise knowledge.\n\n"
                "## Domains\n\n"
                "- [[engineering/index]] — Architecture, services, and API contracts\n"
                "- [[analytics/index]] — Canonical business metrics and database schemas\n"
                "- [[operations/index]] — Runbooks and incident playbooks\n"
            ),
            "engineering/index.md": (
                f"---\ntype: index\nid: engineering/index\ntitle: Engineering\nupdated_at: {today}\n---\n\n"
                "# Engineering\n\nArchitecture definitions and API contracts.\n"
            ),
            "analytics/index.md": (
                f"---\ntype: index\nid: analytics/index\ntitle: Analytics\nupdated_at: {today}\n---\n\n"
                "# Analytics\n\nCanonical business metrics and table schemas.\n"
            ),
            "operations/index.md": (
                f"---\ntype: index\nid: operations/index\ntitle: Operations\nupdated_at: {today}\n---\n\n"
                "# Operations\n\nProduction runbooks and operational guides.\n"
            ),
        }

    return {
        "index.md": (
            f"---\ntype: index\nid: index\ntitle: Project Brain\nupdated_at: {today}\n---\n\n"
            "# Project Brain\n\nDeterministic knowledge map for this repository.\n\n"
            "## Core Concepts\n\n"
            "- [[architecture]] — System modules, boundaries, and data flow\n"
            "- [[commands]] — Build, test, lint, and deployment commands\n"
            "- [[gotchas]] — Known pitfalls and hard-won rules\n"
        ),
        "architecture.md": (
            f"---\ntype: architecture\nid: architecture\ntitle: Architecture Overview\n"
            f"updated_at: {today}\ntags: [core]\n---\n\n"
            "# Architecture Overview\n\nSummarize core modules and boundaries. See [[commands]] for workflows.\n"
        ),
        "commands.md": (
            f"---\ntype: runbook\nid: commands\ntitle: Common Commands\n"
            f"updated_at: {today}\ntags: [core, cli]\n---\n\n"
            "# Common Commands\n\nList verified build, test, and lint commands.\n"
        ),
        "gotchas.md": (
            f"---\ntype: gotcha\nid: gotchas\ntitle: Known Gotchas\n"
            f"updated_at: {today}\ntags: [core]\n---\n\n"
            "# Known Gotchas\n\nCapture recurring bugs and constraints so agents avoid repeating mistakes.\n"
        ),
    }


def cmd_init(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    today = date.today().isoformat()
    root.mkdir(parents=True, exist_ok=True)
    for d in ("sources", "journals"):
        (root / d).mkdir(parents=True, exist_ok=True)

    created: list[str] = []
    for rel, content in _preset_files(args.preset, today).items():
        dest = root / rel
        if dest.exists() and not args.overwrite:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
        created.append(rel)

    print(f"Initialized OKF ({args.preset}) at {root} ({len(created)} files created)")
    for rel in created:
        print(f"  + {rel}")
    return 0


# ---- Subcommand: search (Pure-Stdlib BM25F + --for-path + --outline) ----


def _tokenize_search(text: str, dedupe: bool = False) -> list[str]:
    """Tokenize bilingual & code text into lowercase words, CamelCase/snake_case sub-tokens, and CJK 2-grams."""
    if not text:
        return []
    out: list[str] = []
    for chunk in _TOKEN_CHUNK_RE.findall(text):
        if "\u4e00" <= chunk[0] <= "\u9fff":
            if len(chunk) == 1:
                out.append(chunk)
            else:
                out.extend(chunk[i : i + 2] for i in range(len(chunk) - 1))
            continue
        low = chunk.lower()
        out.append(low)
        parts: list[str] = []
        for seg in chunk.split("_"):
            if not seg:
                continue
            camel = _CAMEL_SPLIT_RE.findall(seg)
            parts.extend(p.lower() for p in camel) if len(camel) > 1 else parts.append(seg.lower())
        if len(parts) > 1:
            out.extend(p for p in parts if p and p != low)
    return list(dict.fromkeys(out)) if dedupe else out


def _match_code_ref(file_path: str, ref_pattern: str) -> int:
    norm_f = file_path.replace("\\", "/").strip().lstrip("./").lstrip("/")
    norm_r = ref_pattern.replace("\\", "/").strip().lstrip("./").lstrip("/")
    if not norm_f or not norm_r:
        return 0
    if norm_f == norm_r:
        return 100
    dir_ref = norm_r.rstrip("/")
    if dir_ref and norm_f.startswith(f"{dir_ref}/"):
        return 75
    if any(ch in norm_r for ch in ("*", "?", "[")):
        if fnmatch.fnmatch(norm_f, norm_r):
            return 85
        if "/**/" in norm_r and fnmatch.fnmatch(norm_f, norm_r.replace("/**/", "/")):
            return 85
    return 0


def _build_bm25f_index(nodes: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Build an in-memory inverted-index BM25F structure over OKF nodes."""
    entries: list[dict[str, Any]] = []
    postings: dict[str, list[int]] = defaultdict(list)

    for nid, info in nodes.items():
        fm = info["frontmatter"] or {}
        title = str(fm.get("title") or Path(nid).name)
        doc_type = str(fm.get("type") or "unknown")
        tags = fm.get("tags") if isinstance(fm.get("tags"), list) else []
        aliases = fm.get("aliases") if isinstance(fm.get("aliases"), list) else []
        code_refs = fm.get("code_refs") if isinstance(fm.get("code_refs"), list) else []

        field_tokens = {
            "id": _tokenize_search(nid.replace("/", " ").replace("-", " ")),
            "title": _tokenize_search(title),
            "aliases": _tokenize_search(" ".join(str(a) for a in aliases)),
            "code_refs": _tokenize_search(" ".join(str(r).replace("/", " ").replace(".", " ") for r in code_refs)),
            "tags": _tokenize_search(" ".join(str(t) for t in tags)),
            "body": _tokenize_search(info["body"]),
        }
        field_tfs = {f: Counter(toks) for f, toks in field_tokens.items()}
        field_lens = {f: len(toks) for f, toks in field_tokens.items()}

        idx = len(entries)
        seen: set[str] = set()
        for tf_map in field_tfs.values():
            seen.update(tf_map.keys())
        for term in seen:
            postings[term].append(idx)

        entries.append({
            "id": nid,
            "info": info,
            "fm": fm,
            "title": title,
            "type": doc_type,
            "code_refs": code_refs,
            "field_tfs": field_tfs,
            "field_lens": field_lens,
            "id_low": nid.lower(),
            "title_low": title.lower(),
            "body_low": info["body"].lower(),
        })

    n_docs = len(entries)
    avgdl = {
        f: (sum(e["field_lens"][f] for e in entries) / n_docs) if n_docs > 0 else 1.0
        for f in _BM25F_FIELDS
    }
    return {"entries": entries, "n": n_docs, "avgdl": avgdl, "postings": postings}


def cmd_search(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    if not root.exists():
        return _emit_error("not_found", f"directory not found: {root}", args.json)

    query = (args.query or "").strip()
    for_path = (args.for_path or "").strip()
    if not query and not for_path:
        return _emit_error("missing_query", "provide a search query or `--for-path <file>`.", args.json)

    q_tokens = _tokenize_search(query, dedupe=True)
    raw_tokens = [t.lower() for t in query.split() if t.strip()]

    state = build_repo_state(root)
    index = _build_bm25f_index(state["nodes"])
    entries = index["entries"]
    n_docs = index["n"]
    avgdl = index["avgdl"]
    postings = index["postings"]

    def idf_of(term: str) -> float:
        df = len(postings.get(term, ()))
        return math.log(1.0 + (n_docs - df + 0.5) / (df + 0.5))

    candidate_indices: set[int] = set()
    if for_path:
        candidate_indices = set(range(n_docs))
    else:
        for term in q_tokens:
            if term in postings:
                candidate_indices.update(postings[term])
        if not candidate_indices:
            candidate_indices = set(range(n_docs))

    hits: list[dict[str, Any]] = []
    for idx in candidate_indices:
        entry = entries[idx]
        info = entry["info"]
        fm = entry["fm"]

        score = 0.0
        matched_ref = ""
        if for_path and entry["code_refs"]:
            for ref in entry["code_refs"]:
                sc = float(_match_code_ref(for_path, str(ref)))
                if sc > score:
                    score = sc
                    matched_ref = str(ref)

        if q_tokens or raw_tokens:
            for term in q_tokens:
                if term not in postings:
                    continue
                pseudo_tf = 0.0
                for fname, (weight, b) in _BM25F_FIELDS.items():
                    tf = entry["field_tfs"][fname].get(term, 0)
                    if tf == 0:
                        continue
                    field_avg = avgdl[fname] or 1.0
                    dl = entry["field_lens"][fname]
                    norm = (1.0 - b) + b * (dl / field_avg)
                    pseudo_tf += weight * (tf / norm)
                if pseudo_tf > 0.0:
                    score += idf_of(term) * (pseudo_tf * (_BM25F_K1 + 1.0)) / (pseudo_tf + _BM25F_K1)

            for raw in raw_tokens:
                if raw in entry["id_low"]:
                    score += 1.5
                elif raw in entry["title_low"]:
                    score += 1.0
                elif raw in entry["body_low"]:
                    score += 0.35

        if score <= 0.0:
            continue

        doc_status = str(fm.get("status") or "").strip().lower()
        superseded_by = str(fm.get("superseded_by") or "").strip()
        if doc_status == "deprecated":
            score *= 0.35

        snippet = f"code_ref: {matched_ref}" if matched_ref else ""
        if not snippet:
            needles = raw_tokens + q_tokens
            for line in info["body"].splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                low = stripped.lower()
                if any(tok in low for tok in needles):
                    snippet = stripped[:140]
                    break

        hit: dict[str, Any] = {
            "id": entry["id"],
            "path": info["path"],
            "title": entry["title"],
            "type": entry["type"],
            "score": round(score, 4),
            "snippet": snippet,
        }
        if doc_status:
            hit["status"] = doc_status
        if superseded_by:
            hit["superseded_by"] = superseded_by
        if getattr(args, "outline", False):
            headings, summary = extract_outline_parts(info["body"])
            hit["headings"] = headings
            hit["summary"] = summary
        hits.append(hit)

    hits.sort(key=lambda h: (-h["score"], h["id"]))
    hits = hits[: args.limit]

    if args.json:
        print(json.dumps(hits, ensure_ascii=False, indent=2))
    else:
        label = query or f"--for-path {for_path}"
        if not hits:
            print(f"No matches for `{label}` in {root}")
        for h in hits:
            status_tag = f" [deprecated -> {h['superseded_by']}]" if h.get("status") == "deprecated" and h.get("superseded_by") else (
                " [deprecated]" if h.get("status") == "deprecated" else ""
            )
            print(f"[{h['score']}] {h['id']} ({h['type']}){status_tag} — {h['title']}")
            if h["snippet"]:
                print(f"    {h['snippet']}")
            if h.get("headings"):
                print(f"    outline: {' | '.join(h['headings'][:6])}")
    return 0


# ---- Subcommand: context (1-turn bundled progressive disclosure) ----


def _render_node_outline(info: dict[str, Any], nodes: dict[str, dict[str, Any]], short_name_map: dict[str, list[str]]) -> str:
    fm = info["frontmatter"] or {}
    title = str(fm.get("title") or Path(info["id"]).name)
    doc_type = str(fm.get("type") or "unknown")
    meta_parts = [f"type={doc_type}"]
    for key in ("status", "trust", "updated_at", "superseded_by"):
        val = fm.get(key)
        if val:
            meta_parts.append(f"{key}={val}")
    if fm.get("protected"):
        meta_parts.append("protected=true")
    headings, summary = extract_outline_parts(info["body"])
    resolved_links: list[str] = []
    for _, raw_target in info["raw_links"]:
        st, ms = resolve_link(raw_target, nodes, short_name_map)
        if st == "ok" and ms[0] not in resolved_links:
            resolved_links.append(ms[0])
    lines = [f"# {title} ({', '.join(meta_parts)})"]
    if summary:
        lines.append(f"Summary: {summary}")
    if headings:
        lines.append("Headings: " + " | ".join(headings))
    if resolved_links:
        lines.append("Links: " + ", ".join(f"[[{x}]]" for x in resolved_links))
    return "\n".join(lines)


def cmd_context(args: argparse.Namespace) -> int:
    """Load a target node + N-hop explicit links in one turn within a line budget."""
    root = Path(args.root).resolve()
    if not root.exists():
        return _emit_error("not_found", f"directory not found: {root}", args.json)

    state = build_repo_state(root)
    nodes = state["nodes"]
    short_name_map = state["short_name_map"]

    target = args.node_id.strip("/")
    if target.endswith(".md"):
        target = target[:-3]
    status, matches = resolve_link(target, nodes, short_name_map)
    if status != "ok":
        return _emit_error("node_not_found", f"node not found or ambiguous: {target}", args.json)

    start_id = matches[0]
    visited = {start_id}
    queue: deque[tuple[str, int]] = deque([(start_id, 0)])
    bundle: list[dict[str, Any]] = []
    used_lines = 0
    truncated = False
    outline_mode = bool(getattr(args, "outline", False))

    while queue:
        curr, depth = queue.popleft()
        info = nodes[curr]
        remaining = args.max_lines - used_lines
        if remaining <= 0:
            truncated = True
            break

        raw_content = _render_node_outline(info, nodes, short_name_map) if outline_mode else info["text"]
        content_lines = raw_content.splitlines()
        clipped = False
        if len(content_lines) > remaining:
            content_lines = content_lines[:remaining]
            clipped = True
            truncated = True

        used_lines += len(content_lines)
        bundle.append({
            "id": curr,
            "path": info["path"],
            "hop": depth,
            "lines": len(content_lines),
            "clipped": clipped,
            "content": "\n".join(content_lines),
        })

        if depth < args.hops and not clipped:
            for _, link_target in info["raw_links"]:
                st, ms = resolve_link(link_target, nodes, short_name_map)
                if st == "ok" and ms[0] not in visited:
                    visited.add(ms[0])
                    queue.append((ms[0], depth + 1))

    payload = {
        "root": str(root),
        "entry": start_id,
        "hops": args.hops,
        "outline": outline_mode,
        "total_lines": used_lines,
        "truncated": truncated,
        "files": bundle,
    }

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        mode_tag = " [OUTLINE]" if outline_mode else ""
        print(f"# OKF Context Bundle{mode_tag}: `{start_id}` ({len(bundle)} files, {used_lines} lines, hops<={args.hops})\n")
        for item in bundle:
            marker = " [CLIPPED]" if item["clipped"] else ""
            print(f"=== [{item['hop']}-hop] {item['path']}{marker} ===")
            print(item["content"])
            print()
        if truncated:
            print(f"[Notice] Output capped at --max-lines {args.max_lines}. Increase --max-lines or query specific sub-nodes.")
    return 0


# ---- Subcommand: lint (OKF v0.3 + optional --security hygiene scan) ----


def _parse_stale_after_days(raw: str) -> int | None:
    m = STALE_AFTER_RE.match(raw.strip())
    if not m:
        return None
    amount = int(m.group(1))
    unit = (m.group(2) or "d").lower()
    mult = {"d": 1, "w": 7, "m": 30}[unit]
    return amount * mult


def _looks_like_placeholder(snippet: str) -> bool:
    low = snippet.lower()
    return any(hint in low for hint in _PLACEHOLDER_HINTS)


def scan_security(info: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Scan an OKF file for hardcoded secrets and prompt-injection / tamper directives."""
    sec_errors: list[dict[str, Any]] = []
    sec_warnings: list[dict[str, Any]] = []
    path = info["path"]
    lines = info["text"].splitlines()

    # 1. Secret leaks checked across ALL lines (secrets inside code fences are still leaks)
    for lineno, line in enumerate(lines, start=1):
        for code, msg, pattern in _SECRET_RULES:
            m = pattern.search(line)
            if m and not _looks_like_placeholder(m.group(0)):
                sec_errors.append({"file": path, "line": lineno, "code": code, "message": msg})

    # 2. Prompt injection & shell persistence directives checked on prose lines (outside code fences)
    for lineno, cleaned in strip_code_and_fences(lines):
        for code, msg, pattern in _INJECTION_ERROR_RULES:
            if pattern.search(cleaned):
                sec_errors.append({"file": path, "line": lineno, "code": code, "message": msg})
        for code, msg, pattern in _INJECTION_WARN_RULES:
            if pattern.search(cleaned):
                sec_warnings.append({"file": path, "line": lineno, "code": code, "message": msg})

    return sec_errors, sec_warnings


def cmd_lint(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    if not root.exists():
        return _emit_error("not_found", f"directory not found: {root}", args.json)

    state = build_repo_state(root)
    nodes = state["nodes"]
    short_name_map = state["short_name_map"]

    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    in_degree: dict[str, int] = defaultdict(int)
    today = date.today()
    security_enabled = bool(getattr(args, "security", False))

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

            # OKF v0.3 lifecycle fields: status, superseded_by, trust, stale_after
            doc_status = str(fm.get("status") or "").strip().lower()
            superseded_by = str(fm.get("superseded_by") or "").strip()
            if doc_status and doc_status not in VALID_STATUSES:
                warnings.append({
                    "file": path,
                    "line": 1,
                    "code": "invalid_status",
                    "message": f"Invalid `status` value `{doc_status}`; expected one of {sorted(VALID_STATUSES)}",
                })
            if doc_status == "deprecated" and not superseded_by:
                warnings.append({
                    "file": path,
                    "line": 1,
                    "code": "deprecated_without_replacement",
                    "message": "Concept marked `status: deprecated` should specify `superseded_by`",
                })
            if superseded_by:
                sup_target = superseded_by
                m_wiki = WIKI_LINK_RE.search(sup_target)
                if m_wiki:
                    sup_target = m_wiki.group(1).split("|", 1)[0].split("#", 1)[0].strip()
                if sup_target.endswith(".md"):
                    sup_target = sup_target[:-3]
                st_sup, ms_sup = resolve_link(sup_target, nodes, short_name_map)
                if st_sup != "ok":
                    errors.append({
                        "file": path,
                        "line": 1,
                        "code": "broken_superseded_by",
                        "message": f"`superseded_by` target `{superseded_by}` does not resolve to a unique concept",
                    })
                else:
                    in_degree[ms_sup[0]] += 1

            trust_val = str(fm.get("trust") or "").strip().lower()
            if trust_val and trust_val not in VALID_TRUST_TIERS:
                warnings.append({
                    "file": path,
                    "line": 1,
                    "code": "invalid_trust",
                    "message": f"Invalid `trust` value `{trust_val}`; expected one of {sorted(VALID_TRUST_TIERS)}",
                })

            effective_stale_days = args.stale_days
            stale_after_raw = str(fm.get("stale_after") or "").strip()
            if stale_after_raw:
                parsed_days = _parse_stale_after_days(stale_after_raw)
                if parsed_days is None:
                    warnings.append({
                        "file": path,
                        "line": 1,
                        "code": "invalid_stale_after",
                        "message": f"Invalid `stale_after` duration `{stale_after_raw}` (expected e.g. 30d, 4w, 3m)",
                    })
                else:
                    effective_stale_days = parsed_days

            updated_raw = str(fm.get("updated_at", "") or "")
            m = ISO_DATE_RE.match(updated_raw)
            if m and effective_stale_days > 0:
                try:
                    updated_dt = date.fromisoformat(m.group(1))
                    age = (today - updated_dt).days
                    if age > effective_stale_days:
                        warnings.append({
                            "file": path,
                            "line": 1,
                            "code": "stale_document",
                            "message": f"`updated_at` ({m.group(1)}) is {age} days old (> {effective_stale_days}d)",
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
                    "message": f"Broken link `{target}` does not resolve to any file",
                })

        if security_enabled:
            sec_e, sec_w = scan_security(info)
            errors.extend(sec_e)
            warnings.extend(sec_w)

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
        "security_checked": security_enabled,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        sec_note = ", security=on" if security_enabled else ""
        print(f"OKF Lint: {root} ({len(nodes)} files checked{sec_note})")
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


# ---- Subcommand: graph & impact ----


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
        for _, target in info["raw_links"]:
            status, matches = resolve_link(target, nodes, short_name_map)
            if status == "ok":
                add_edge(nid, matches[0], "link", 1)
            else:
                broken_links += 1

        if nid != "index":
            parts = nid.split("/")
            parent_index = f"{'/'.join(parts[:-1])}/index" if len(parts) > 1 and not info["is_index"] else (
                f"{'/'.join(parts[:-2])}/index" if len(parts) > 2 else "index"
            )
            if parent_index in included_ids and parent_index != nid:
                add_edge(parent_index, nid, "hierarchy", 0.5)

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
        return _emit_error("not_found", f"directory not found: {root}", args.json)

    graph = build_graph_data(root, include_sources=True, include_journals=False)
    node_map = {n["id"]: n for n in graph["nodes"]}
    target_id = args.node_id.strip("/")
    if target_id.endswith(".md"):
        target_id = target_id[:-3]

    if target_id not in node_map:
        return _emit_error("node_not_found", f"node not found: {target_id}", args.json)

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


# ---- Subcommand: schema (machine-readable CLI contract) ----


def cmd_schema(args: argparse.Namespace) -> int:
    schema = {
        "tool": "okf_check.py",
        "version": TOOL_VERSION,
        "okf_spec_version": OKF_SPEC_VERSION,
        "graph_schema_version": GRAPH_SCHEMA_VERSION,
        "exit_codes": {
            "0": "Success (or lint passed with 0 errors)",
            "1": "Lint completed with one or more errors",
            "2": "Usage error, missing directory, or unresolved node",
        },
        "link_syntax": ["[[wiki-link]]", "[text](relative/path.md)"],
        "search_engine": {
            "algorithm": "BM25F",
            "k1": _BM25F_K1,
            "fields": {k: {"weight": w, "b": b} for k, (w, b) in _BM25F_FIELDS.items()},
        },
        "commands": {
            "init": {"args": ["root"], "flags": ["--preset", "--overwrite"]},
            "search": {"args": ["root", "query?"], "flags": ["--for-path", "--limit", "--outline", "--json"]},
            "context": {"args": ["root", "node_id"], "flags": ["--hops", "--max-lines", "--outline", "--json"]},
            "lint": {"args": ["root"], "flags": ["--stale-days", "--max-lines", "--security", "--json"]},
            "graph": {"args": ["root"], "flags": ["--format", "--output", "--include-sources", "--include-journals"]},
            "impact": {"args": ["root", "node_id"], "flags": ["--hops", "--json"]},
            "schema": {"args": [], "flags": ["--json"]},
        },
    }
    if args.json:
        print(json.dumps(schema, ensure_ascii=False, indent=2))
    else:
        print(f"okf_check.py v{TOOL_VERSION} (OKF v{OKF_SPEC_VERSION}, Graph Schema v{GRAPH_SCHEMA_VERSION})")
        print("Commands:", ", ".join(schema["commands"].keys()))
        print("Exit codes: 0=ok, 1=lint_errors, 2=usage_or_not_found")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="okf_check.py", description="OKF v0.3 offline toolkit for AI agents")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Bootstrap a minimal OKF repository skeleton")
    p_init.add_argument("root", help="Target OKF repository directory")
    p_init.add_argument("--preset", choices=["project", "memory", "company"], default="project")
    p_init.add_argument("--overwrite", action="store_true", help="Overwrite existing files")
    p_init.set_defaults(func=cmd_init)

    p_search = sub.add_parser(
        "search", help="Fast local BM25F search across id/title/aliases/code_refs/tags/body or --for-path"
    )
    p_search.add_argument("root", help="Path to OKF repository root")
    p_search.add_argument("query", nargs="?", default="", help="Search keywords (optional with --for-path)")
    p_search.add_argument("--for-path", help="Match concepts governing a source file via code_refs")
    p_search.add_argument("--limit", type=int, default=10, help="Max results (default: 10)")
    p_search.add_argument("--outline", action="store_true", help="Include headings and summary per hit")
    p_search.add_argument("--json", action="store_true", help="Output JSON results")
    p_search.set_defaults(func=cmd_search)

    p_ctx = sub.add_parser("context", help="Bundle a node + N-hop explicit links in one turn")
    p_ctx.add_argument("root", help="Path to OKF repository root")
    p_ctx.add_argument("node_id", help="Entry node ID (e.g. index or architecture)")
    p_ctx.add_argument("--hops", type=int, default=1, help="Max link expansion depth (default: 1)")
    p_ctx.add_argument("--max-lines", type=int, default=300, help="Line budget cap (default: 300)")
    p_ctx.add_argument("--outline", action="store_true", help="Emit compact metadata + headings + links instead of full body")
    p_ctx.add_argument("--json", action="store_true", help="Output JSON bundle")
    p_ctx.set_defaults(func=cmd_context)

    p_lint = sub.add_parser("lint", help="Audit OKF repository health (with optional --security scan)")
    p_lint.add_argument("root", help="Path to OKF repository root")
    p_lint.add_argument("--stale-days", type=int, default=90, help="Warn if updated_at is older than N days (default: 90)")
    p_lint.add_argument("--max-lines", type=int, default=200, help="Recommended max lines per concept file (default: 200)")
    p_lint.add_argument("--security", action="store_true", help="Scan for hardcoded secrets and prompt-injection directives")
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

    p_schema = sub.add_parser("schema", help="Output machine-readable CLI capabilities and exit codes")
    p_schema.add_argument("--json", action="store_true", help="Output JSON schema")
    p_schema.set_defaults(func=cmd_schema)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
