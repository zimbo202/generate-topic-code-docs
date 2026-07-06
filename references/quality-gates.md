# Quality Gates

Run these checks before considering the document complete.

| ID | Check | Pass Condition |
|---|---|---|
| Q01 | Function coverage | discovered functions == documented function sections == function anchors |
| Q02 | ID uniqueness | function IDs, anchors, subflow IDs, and per-diagram Mermaid node IDs are unique |
| Q03 | Global call graph consistency | model `edges`, `global_call_graph`, textual callees, call graph edges, and highlighted call nodes agree |
| Q03a | Global graph layout | global call graph diagrams are rendered horizontally with Mermaid `flowchart LR` |
| Q04 | Call sites | every internal edge has at least one current source call site |
| Q05 | Dependency layers | layers are computed from the global graph; callees are not later than callers; SCCs are handled explicitly |
| Q06 | Flow coverage | every major entry stage is documented and every local flow is a subgraph of the global call graph |
| Q07 | Internal flow coverage | every non-leaf graph node and every important leaf function has a function-internal call-flow diagram covering explicit branches, loops, early exits, terminal errors, and internal call points |
| Q07a | Oversized internal flow splitting | oversized internal flows are first modeled as complete internal flow graphs; overview/submodule diagrams are derived from that complete graph and do not replace it |
| Q08 | Mermaid nodes | all edge endpoints, class nodes, and click nodes are defined in the same diagram |
| Q09 | Mermaid highlights | every highlighted node corresponds to a direct internal call point |
| Q10 | Mermaid navigation | click targets exist, but normal Markdown links remain mandatory |
| Q11 | Markdown links | relative file links exist and anchor links resolve uniquely |
| Q12 | Source links | source files exist and linked start lines are valid for the current checkout |
| Q13 | Tables | each table row has the same column count as its header |
| Q14 | Naming | filename, H1, and self references are consistent when a naming convention exists |
| Q15 | References | referenced design docs, tests, and support files exist |
| Q16 | Formatting | code fences are balanced; no trailing whitespace in generated files |
| Q17 | Mermaid rendering | if `mmdc` is available, each Mermaid block parses |
| Q18 | Source safety | documentation generation did not modify source files unexpectedly |
| Q19 | Workspace safety | unrelated user changes were not overwritten |
| Q20 | Open questions | unresolved facts appear in limitations or pending-confirmation sections |

The bundled `scripts/validate_topic_doc.py` covers Markdown links, anchors, tables, source lines, Mermaid structural checks, and optional model/document consistency. It does not replace semantic review of source behavior.
