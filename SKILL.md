---
name: generate-topic-code-docs
description: Generate stable, auditable Markdown documentation for complex code topics. Use when Codex needs to document a feature or subsystem across source files, tests, generated code, schemas, or design docs with function coverage, call graphs, Mermaid diagrams, source links, a structured topic model, validation gates, or incremental updates.
---

# Generate Topic Code Docs

Use this skill to create or update a complex-topic code explanation document from current repository facts. The workflow is model-first: discover scope and symbols, build a structured topic model, then render Markdown and validate consistency.

## Required Inputs

Confirm or infer these before generating final Markdown:

- `TOPIC`: topic name and one-sentence boundary.
- `REPO_ROOT`: repository root.
- `SOURCE_SCOPE`: source files, directories, entry symbols, or search hints.
- `OUTPUT_DOC`: Markdown output path.
- `REFERENCE_DOC`: optional high-quality same-style document. Use it for organization and formatting only, not as factual evidence.

Recommended inputs: `ENTRY_POINTS`, `SUPPORTING_DOCS`, `TEST_SCOPE`, `BUILD_CONTEXT`, `TARGET_RENDERER`, `REVISION`, and `LANGUAGE`.

Defaults:

- Output language is Chinese; code identifiers stay unchanged.
- Target renderer is GitHub Markdown.
- Modify only `OUTPUT_DOC`, the topic model, and explicitly requested generated artifacts.
- Include lambdas that participate in topic control or calls.
- Include macro-generated functions only when they have independent runtime semantics.
- Treat external APIs as dependencies to explain, not functions to document independently.

## Workflow

1. Read applicable `AGENTS.md` instructions. If `.codegraph/` exists at the repository root, use CodeGraph before grep/find or direct file reading for code discovery.
2. Check whether `OUTPUT_DOC` or model files already exist. Preserve stable function IDs during updates and do not overwrite unrelated user edits.
3. Establish topic scope from `SOURCE_SCOPE`, entry points, adjacent definitions, registration/factory paths, key data objects, and tests. Record included files and excluded neighboring modules with reasons.
4. Discover all in-scope functions with at least two methods when possible: CodeGraph, compiler database/AST, language indexer, tree-sitter/ctags, or text search as a cross-check only.
5. Build a structured topic model before writing the final document. Track function IDs, qualified names, source ranges, kinds, direct internal callees, callback callees, external calls, branches, loops, returns, failure paths, invariants, evidence, the global internal call graph, major flows, and uncertainties.
6. Generate the global function call graph for the complete `SOURCE_SCOPE` first and render it horizontally with Mermaid `flowchart LR`. Treat the model `edges` collection as the canonical global graph edge set; include direct, callback, delayed, registration, and macro relationships with their types.
7. Derive dependency layers from the global graph only: collapse SCCs, compute levels on the collapsed DAG, and put callees no later than callers. Do not compute layers independently per major flow.
8. Identify major business flows from entry functions, control flow, design docs, and tests, then extract each local `flowchart LR` as an induced or explicitly justified subgraph of the global graph. Local flow diagrams may omit unrelated global nodes for readability, but every local edge must come from the global graph and keep the same edge type.
9. Generate function sections by global dependency layer. Each function section must include a stable HTML anchor, source link, kind, input/output, goal, direct internal callees, full flow, branches/loops, side effects, failure/skip/fallback/exception paths, and invariants.
10. Add `flowchart TD` function-internal call-flow diagrams for every function that is a non-leaf node in the global graph or any local flow graph. Also add one for leaf functions that contain important business, state, validation, CFG/data mutation, lifecycle, error-handling, or resource-management logic.
11. For an oversized function-internal call-flow diagram, first build and record the complete internal flow graph, then derive overview/submodule diagrams from that complete graph. Splitting is a readability layer, not a replacement for the complete internal flow.
12. Validate the output document using `scripts/validate_topic_doc.py` and any project-specific checks. Fix failures before final response.

## Document Rules

- Use stable IDs based on topic role, not line numbers. Keep IDs during refactors and add an ID migration table when changing published IDs.
- Use explicit anchors such as `<a id="func-a01"></a>`.
- In "被调用的函数", list only direct topic-internal callees and link them with normal Markdown anchors.
- Render a complete global call graph horizontally with `flowchart LR` or, when too large, a complete global graph index plus partitioned horizontal global overview. Major-flow diagrams are subsets derived from that global graph, not separately inferred diagrams.
- Function-internal call-flow diagrams are mandatory for all non-leaf function nodes in all call-relationship diagrams, plus important leaf functions. Give each required internal flow a stable anchor such as `<a id="flow-a01"></a>`.
- When a required internal flow is too large, keep a complete internal flow graph as the source of truth and derive submodule diagrams from it. Submodule diagrams must not omit branches, loops, exits, or internal call points from the complete flow.
- Keep Mermaid `click` links as an enhancement only. Every function node with an independent function section should also be reachable through normal Markdown links.
- Highlight only direct topic-internal call sites in function-internal Mermaid diagrams. Use `classDef callNode ...`; do not highlight external API calls.
- Put unknown or inferred facts into "限制与待确认项"; do not present them as confirmed source behavior.
- Source links must be regenerated from current parsing results on every update.

## Resources

Read only the resource needed for the current task:

- `references/topic-model-schema.md`: expected model fields and consistency rules.
- `references/quality-gates.md`: required validation gates before completion.
- `references/full-workflow-and-prompts.md`: the complete original workflow and phased prompts; read when implementing the full process or resolving ambiguity.

Use `scripts/validate_topic_doc.py` after rendering a document:

```bash
python3 .codex/skills/generate-topic-code-docs/scripts/validate_topic_doc.py OUTPUT_DOC --repo-root REPO_ROOT --model topic-model.yaml
```

If no model exists yet, run the script without `--model` for Markdown, link, anchor, table, source-line, and Mermaid structural checks.

## Final Response

Report the output document path, model path if created, counts for files/functions/internal edges/major flows/diagrams, validation command results, and any remaining user-confirmation items.
