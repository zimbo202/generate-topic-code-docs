# Topic Model Schema

Use JSON or YAML. Keep this model as the single source for function lists, anchors, the global call graph, derived flow diagrams, layers, and coverage statistics.

## Required Top-Level Fields

```yaml
topic:
  name: string
  revision: string
  source_scope: [path-or-symbol]
  entry_points: [qualified-symbol]

prefixes:
  E: Entry and lifecycle
  A: Analysis
  T: Transformation
  V: Validation
  L: Lambda
  U: Utility

functions:
  - id: A01
    name: shortName
    qualified_name: namespace::shortName
    file: src/file.cpp
    start_line: 10
    end_line: 42
    kind: free_function | member_function | constructor | destructor | lambda | macro_generated_function | template
    role: analysis
    signature: string
    summary: string
    inputs: []
    outputs: []
    side_effects: []
    direct_internal_callees: []
    callback_callees: []
    external_calls: []
    branches: []
    loops: []
    returns: []
    failure_paths: []
    invariants: []
    requires_internal_flow_diagram: true
    internal_flow_reason: non_leaf | important_leaf
    internal_flow_diagram:
      id: flow-a01
      complete: true
      split_from_complete: false
      subflows: []
    evidence:
      - file: src/file.cpp
        lines: 10-42

edges:
  - caller: A02
    callee: A01
    type: direct | callback | delayed | registration | macro
    call_sites:
      - file: src/file.cpp
        line: 25

global_call_graph:
  layout: LR
  nodes: [A01, A02]
  edges:
    - caller: A02
      callee: A01
      type: direct
  sccs:
    - id: scc-1
      functions: [A01]
  layers:
    "0": [A01]
    "1": [A02]

major_flows:
  - id: stage-analysis
    name: Candidate analysis
    entry: E01
    functions: [E01, A01, A02]
    edges:
      - caller: E01
        callee: A02
        type: direct

subflows:
  - function: T07
    id: t07-subflow-1
    name: Precondition and normalization
    line_range: 240-278

uncertainties:
  - fact: string
    reason: string
    impact: string
```

## Consistency Rules

- `functions.id` is globally unique.
- Function anchors are `func-<lowercase-id>`, for example `A01` -> `func-a01`.
- Every internal edge uses existing function IDs and has at least one call site.
- `edges` is the canonical global internal call graph edge set.
- `global_call_graph.nodes` must equal the discovered function ID set. `global_call_graph.edges` must equal `edges` by `(caller, callee, type)`.
- `global_call_graph.layout` must be `LR`; render global call graphs horizontally with Mermaid `flowchart LR`.
- Dependency layers are computed only from the global graph after collapsing SCCs. A callee must not be later than its caller unless both are in the same SCC.
- Every `major_flows[*].functions` item must be a global graph node. Every `major_flows[*].edges` item must be a global graph edge with the same type.
- For each function, `direct_internal_callees` equals the unique `callee` set from `edges` where `caller` is the function and `type` is `direct`.
- Every function that is non-leaf in the global graph or any `major_flows` graph must set `requires_internal_flow_diagram: true`.
- Leaf functions with important business, state, validation, CFG/data mutation, lifecycle, error-handling, or resource-management logic must also set `requires_internal_flow_diagram: true` and explain why in `internal_flow_reason`.
- Required internal flow diagrams must have stable IDs, normally `flow-<lowercase-function-id>`. If split into subflows, the complete internal flow remains the source of truth and subflows must be derived from it.
- Callback, delayed, registration, and macro relationships are recorded separately from direct synchronous calls.
- Any fact that cannot be proven from source, tests, or explicit docs belongs in `uncertainties`.
