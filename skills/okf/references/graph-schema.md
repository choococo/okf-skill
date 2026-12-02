# OKF Graph JSON Schema (v0.1.0)

Standard graph export format for 2D (ECharts, D3, Cytoscape, React Flow) and 3D (`3d-force-graph`, Three.js) frontends.

```json
{
  "schema_version": "0.1.0",
  "generated_at": "2026-12-02T16:40:00Z",
  "root": "company_brain",
  "stats": {
    "node_count": 12,
    "edge_count": 18,
    "orphan_count": 0,
    "broken_link_count": 0
  },
  "nodes": [
    {
      "id": "analytics/metrics/active_users",
      "label": "Weekly Active Users (WAU)",
      "type": "metric",
      "group": "analytics/metrics",
      "path": "analytics/metrics/active_users.md",
      "owner": "data-eng@company.com",
      "updated_at": "2026-12-02",
      "tags": ["core", "kpi"],
      "in_degree": 3,
      "out_degree": 2,
      "val": 5
    }
  ],
  "links": [
    {
      "source": "analytics/metrics/active_users",
      "target": "analytics/tables/customers",
      "relation": "link",
      "weight": 1
    }
  ]
}
```

## Edge Relations

- `link`: explicit `[[wiki-link]]` between OKF nodes (weight `1`).
- `hierarchy`: parent `index.md` / directory membership edge (weight `0.5`).
- `citation`: reference from frontmatter `citations` to another OKF node or external source (weight `0.5`).

## Filtering Defaults

- By default, `sources/` and `journals/` are excluded from the graph export so the visualization reflects curated concepts.
- Pass `--include-sources` or `--include-journals` to include them.
