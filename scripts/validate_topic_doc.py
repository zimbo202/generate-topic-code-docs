#!/usr/bin/env python3
"""Validate generated complex-topic code documentation."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable


@dataclass
class Issue:
    severity: str
    code: str
    message: str
    location: str

    def as_dict(self) -> dict[str, str]:
        return {
            "severity": self.severity,
            "code": self.code,
            "message": self.message,
            "location": self.location,
        }


LINK_RE = re.compile(r"(?<!!)\[([^\]]*)\]\(([^)\n]+)\)")
ANCHOR_RE = re.compile(r"<a\s+id=[\"']([^\"']+)[\"']\s*></a>", re.IGNORECASE)
H1_RE = re.compile(r"^#\s+(.+?)\s*$")
FENCE_RE = re.compile(r"^\s*```([A-Za-z0-9_-]+)?\s*$")
MERMAID_NODE_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_-]*)\s*(?:\[|\(|\{)")
MERMAID_CLICK_RE = re.compile(r"^\s*click\s+([A-Za-z_][A-Za-z0-9_-]*)\s+href\s+\"([^\"]+)\"")
MERMAID_CLASS_RE = re.compile(r"^\s*class\s+([A-Za-z0-9_,\s-]+)\s+([A-Za-z_][A-Za-z0-9_-]*)\s*$")
MERMAID_EDGE_RE = re.compile(
    r"^\s*([A-Za-z_][A-Za-z0-9_-]*(?:\s*(?:\[|\(|\{)[^;]*)?)"
    r"\s*(?:-->|---|-.->|==>|--[^\n]*?-->|-\.[^\n]*?\.->|==[^\n]*?==>)\s*"
    r"([A-Za-z_][A-Za-z0-9_-]*(?:\s*(?:\[|\(|\{)[^;]*)?)"
)
MERMAID_ID_RE = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_-]*)")
SOURCE_LINE_RE = re.compile(r"^(?P<path>.+?)#L(?P<line>\d+)(?:-L\d+)?$")


def add_issue(issues: list[Issue], severity: str, code: str, message: str, location: str) -> None:
    issues.append(Issue(severity, code, message, location))


def strip_angle_target(target: str) -> str:
    target = target.strip()
    if target.startswith("<") and target.endswith(">"):
        return target[1:-1].strip()
    return target


def split_link_target(target: str) -> tuple[str, str]:
    target = strip_angle_target(target)
    target = target.split("?", 1)[0]
    if "#" in target:
        path, anchor = target.split("#", 1)
        return path, anchor
    return target, ""


def is_external_target(target: str) -> bool:
    lowered = target.lower()
    return lowered.startswith(("http://", "https://", "mailto:", "tel:"))


def count_table_cells(line: str) -> int:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    placeholder = "\0"
    line = line.replace(r"\|", placeholder)
    return len(line.split("|"))


def is_table_separator(line: str) -> bool:
    cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell or "") for cell in cells)


def extract_fences(lines: list[str], doc_path: Path, issues: list[Issue]) -> list[tuple[int, list[str]]]:
    mermaid_blocks: list[tuple[int, list[str]]] = []
    in_fence = False
    fence_lang = ""
    fence_start = 0
    buffer: list[str] = []

    for index, line in enumerate(lines, start=1):
        match = FENCE_RE.match(line)
        if not match:
            if in_fence and fence_lang == "mermaid":
                buffer.append(line)
            continue
        if not in_fence:
            in_fence = True
            fence_lang = (match.group(1) or "").lower()
            fence_start = index
            buffer = []
            continue
        if fence_lang == "mermaid":
            mermaid_blocks.append((fence_start, buffer))
        in_fence = False
        fence_lang = ""
        buffer = []

    if in_fence:
        add_issue(
            issues,
            "error",
            "FENCE_UNCLOSED",
            f"Unclosed code fence starting at line {fence_start}",
            f"{doc_path}:{fence_start}",
        )
    return mermaid_blocks


def mask_fenced_blocks(lines: list[str]) -> list[str]:
    masked: list[str] = []
    in_fence = False
    for line in lines:
        if FENCE_RE.match(line):
            in_fence = not in_fence
            masked.append("")
            continue
        masked.append("" if in_fence else line)
    return masked


def validate_anchors(text: str, doc_path: Path, issues: list[Issue]) -> set[str]:
    anchors = ANCHOR_RE.findall(text)
    seen: set[str] = set()
    duplicates: set[str] = set()
    for anchor in anchors:
        if anchor in seen:
            duplicates.add(anchor)
        seen.add(anchor)
    for anchor in sorted(duplicates):
        add_issue(issues, "error", "ANCHOR_DUPLICATE", f"Duplicate anchor #{anchor}", str(doc_path))
    return seen


def validate_links(
    text: str,
    doc_path: Path,
    repo_root: Path,
    anchors: set[str],
    issues: list[Issue],
) -> None:
    doc_dir = doc_path.parent
    for match in LINK_RE.finditer(text):
        label, raw_target = match.groups()
        target = strip_angle_target(raw_target)
        if is_external_target(target):
            continue
        path_part, anchor_part = split_link_target(target)
        location = f"{doc_path}:{text.count(chr(10), 0, match.start()) + 1}"
        if not path_part and anchor_part:
            if anchor_part not in anchors:
                add_issue(issues, "error", "ANCHOR_MISSING", f"Missing local anchor #{anchor_part}", location)
            continue
        if path_part:
            target_path = (doc_dir / path_part).resolve()
            if not target_path.exists():
                add_issue(issues, "error", "LINK_TARGET_MISSING", f"Missing linked file: {path_part}", location)
                continue
            if anchor_part:
                source_match = SOURCE_LINE_RE.match(f"{path_part}#{anchor_part}")
                if source_match:
                    line_no = int(source_match.group("line"))
                    try:
                        total_lines = len(target_path.read_text(encoding="utf-8", errors="replace").splitlines())
                    except OSError as exc:
                        add_issue(issues, "error", "LINK_READ_FAILED", str(exc), location)
                        continue
                    if line_no < 1 or line_no > max(total_lines, 1):
                        add_issue(
                            issues,
                            "error",
                            "SOURCE_LINE_INVALID",
                            f"Line {line_no} is outside {path_part} ({total_lines} lines)",
                            location,
                        )
                elif target_path.suffix.lower() in {".md", ".markdown"}:
                    try:
                        linked_text = target_path.read_text(encoding="utf-8", errors="replace")
                    except OSError as exc:
                        add_issue(issues, "error", "LINK_READ_FAILED", str(exc), location)
                        continue
                    linked_anchors = set(ANCHOR_RE.findall(linked_text))
                    linked_headings = {slugify_heading(m.group(1)) for m in H1_RE.finditer(linked_text)}
                    if anchor_part not in linked_anchors and anchor_part not in linked_headings:
                        add_issue(
                            issues,
                            "warning",
                            "REMOTE_ANCHOR_UNVERIFIED",
                            f"Could not find anchor #{anchor_part} in {path_part}",
                            location,
                        )
        elif label:
            continue
        else:
            add_issue(issues, "warning", "LINK_EMPTY", "Empty Markdown link target", location)


def slugify_heading(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text).strip().lower()
    text = re.sub(r"[^\w\u4e00-\u9fff\s-]", "", text)
    text = re.sub(r"\s+", "-", text)
    return text


def validate_tables(lines: list[str], doc_path: Path, issues: list[Issue]) -> None:
    index = 0
    while index < len(lines) - 1:
        current = lines[index]
        next_line = lines[index + 1]
        if "|" in current and is_table_separator(next_line):
            expected = count_table_cells(current)
            row = index + 2
            while row < len(lines) and "|" in lines[row].strip():
                actual = count_table_cells(lines[row])
                if actual != expected:
                    add_issue(
                        issues,
                        "error",
                        "TABLE_COLUMN_MISMATCH",
                        f"Expected {expected} columns, found {actual}",
                        f"{doc_path}:{row + 1}",
                    )
                row += 1
            index = row
            continue
        index += 1


def validate_global_graph_layout(lines: list[str], doc_path: Path, issues: list[Issue]) -> None:
    in_global_section = False
    in_mermaid = False
    mermaid_start = 0
    waiting_for_direction = False

    for index, line in enumerate(lines, start=1):
        stripped = line.strip()
        if stripped.startswith("#") and "全局函数调用关系图" in stripped:
            in_global_section = True
            in_mermaid = False
            waiting_for_direction = False
            continue
        if in_global_section and stripped.startswith("#") and "全局函数调用关系图" not in stripped:
            if stripped.startswith(("##", "###", "####")):
                in_global_section = False
            continue
        if not in_global_section:
            continue
        fence = FENCE_RE.match(line)
        if fence and not in_mermaid:
            if (fence.group(1) or "").lower() == "mermaid":
                in_mermaid = True
                mermaid_start = index
                waiting_for_direction = True
            continue
        if fence and in_mermaid:
            in_mermaid = False
            waiting_for_direction = False
            continue
        if in_mermaid and waiting_for_direction and stripped:
            if stripped != "flowchart LR":
                add_issue(
                    issues,
                    "error",
                    "GLOBAL_GRAPH_LAYOUT",
                    "Global call graph must use Mermaid `flowchart LR`",
                    f"{doc_path}:{mermaid_start}",
                )
            return


def mermaid_id(fragment: str) -> str:
    match = MERMAID_ID_RE.match(fragment.strip())
    return match.group(1) if match else ""


def validate_mermaid(
    blocks: list[tuple[int, list[str]]],
    anchors: set[str],
    doc_path: Path,
    issues: list[Issue],
) -> None:
    for start_line, block in blocks:
        defined: dict[str, int] = {}
        duplicate_defs: set[str] = set()
        referenced: list[tuple[str, int, str]] = []

        for offset, raw_line in enumerate(block, start=1):
            line_no = start_line + offset
            line = raw_line.split("%%", 1)[0].strip()
            if not line or line.startswith(("flowchart ", "graph ", "subgraph ", "end", "classDef ")):
                continue

            edge = MERMAID_EDGE_RE.match(line)
            if edge:
                left = mermaid_id(edge.group(1))
                right = mermaid_id(edge.group(2))
                for node_id in (left, right):
                    if not node_id:
                        continue
                    referenced.append((node_id, line_no, "edge"))
                    if "[" in line or "(" in line or "{" in line:
                        if node_id in defined and defined[node_id] != line_no:
                            duplicate_defs.add(node_id)
                        defined.setdefault(node_id, line_no)
                continue

            node = MERMAID_NODE_RE.match(line)
            if node:
                node_id = node.group(1)
                if node_id in defined:
                    duplicate_defs.add(node_id)
                defined[node_id] = line_no
                continue

            click = MERMAID_CLICK_RE.match(line)
            if click:
                node_id, href = click.groups()
                referenced.append((node_id, line_no, "click"))
                if href.startswith("#") and href[1:] not in anchors:
                    add_issue(
                        issues,
                        "error",
                        "MERMAID_CLICK_TARGET_MISSING",
                        f"Mermaid click target {href} does not exist",
                        f"{doc_path}:{line_no}",
                    )
                continue

            class_match = MERMAID_CLASS_RE.match(line)
            if class_match:
                node_ids = [item.strip() for item in class_match.group(1).split(",") if item.strip()]
                for node_id in node_ids:
                    referenced.append((node_id, line_no, "class"))
                continue

        for node_id in sorted(duplicate_defs):
            add_issue(
                issues,
                "error",
                "MERMAID_NODE_DUPLICATE",
                f"Mermaid node {node_id} is defined more than once in this diagram",
                f"{doc_path}:{defined.get(node_id, start_line)}",
            )
        for node_id, line_no, kind in referenced:
            if node_id not in defined:
                add_issue(
                    issues,
                    "error",
                    "MERMAID_NODE_UNDEFINED",
                    f"Mermaid {kind} references undefined node {node_id}",
                    f"{doc_path}:{line_no}",
                )


def load_model(path: Path, issues: list[Issue]) -> dict[str, Any] | None:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        add_issue(issues, "error", "MODEL_READ_FAILED", str(exc), str(path))
        return None

    if path.suffix.lower() == ".json":
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            add_issue(issues, "error", "MODEL_JSON_INVALID", str(exc), str(path))
            return None

    try:
        import yaml  # type: ignore
    except ImportError:
        add_issue(
            issues,
            "error",
            "MODEL_YAML_UNAVAILABLE",
            "Install PyYAML or provide the topic model as JSON",
            str(path),
        )
        return None
    try:
        data = yaml.safe_load(text)
    except Exception as exc:  # pragma: no cover - depends on PyYAML exception types.
        add_issue(issues, "error", "MODEL_YAML_INVALID", str(exc), str(path))
        return None
    if not isinstance(data, dict):
        add_issue(issues, "error", "MODEL_SHAPE_INVALID", "Model root must be a mapping", str(path))
        return None
    return data


def parse_documented_callees(text: str) -> dict[str, set[str]]:
    lines = text.splitlines()
    result: dict[str, set[str]] = {}
    current_anchor = ""
    collecting = False

    for line in lines:
        anchor_match = ANCHOR_RE.search(line)
        if anchor_match and anchor_match.group(1).startswith("func-"):
            current_anchor = anchor_match.group(1)
            result.setdefault(current_anchor, set())
            collecting = False
            continue
        if not current_anchor:
            continue
        if "被调用的函数" in line:
            collecting = True
            continue
        if collecting:
            if line.startswith("- ") and "被调用的函数" not in line:
                collecting = False
                continue
            for _, target in LINK_RE.findall(line):
                _, anchor = split_link_target(target)
                if anchor.startswith("func-"):
                    result[current_anchor].add(anchor)
    return result


def edge_key(edge: dict[str, Any]) -> tuple[str, str, str]:
    return (
        str(edge.get("caller", "")),
        str(edge.get("callee", "")),
        str(edge.get("type", "direct")),
    )


def edge_label(key: tuple[str, str, str]) -> str:
    caller, callee, edge_type = key
    return f"{caller}->{callee}:{edge_type}"


def validate_model(
    model: dict[str, Any],
    anchors: set[str],
    documented_callees: dict[str, set[str]],
    model_path: Path,
    issues: list[Issue],
) -> None:
    functions = model.get("functions", [])
    edges = model.get("edges", [])
    if not isinstance(functions, list):
        add_issue(issues, "error", "MODEL_FUNCTIONS_INVALID", "`functions` must be a list", str(model_path))
        return
    if not isinstance(edges, list):
        add_issue(issues, "error", "MODEL_EDGES_INVALID", "`edges` must be a list", str(model_path))
        return

    ids: list[str] = []
    for item in functions:
        if not isinstance(item, dict) or not item.get("id"):
            add_issue(issues, "error", "MODEL_FUNCTION_INVALID", "Function item missing `id`", str(model_path))
            continue
        ids.append(str(item["id"]))

    id_set = set(ids)
    for function_id in sorted({item for item in ids if ids.count(item) > 1}):
        add_issue(issues, "error", "MODEL_FUNCTION_ID_DUPLICATE", f"Duplicate function ID {function_id}", str(model_path))
    functions_by_id = {str(item["id"]): item for item in functions if isinstance(item, dict) and item.get("id")}

    expected_anchors = {f"func-{function_id.lower()}" for function_id in id_set}
    actual_func_anchors = {anchor for anchor in anchors if anchor.startswith("func-")}
    missing_anchors = expected_anchors - actual_func_anchors
    extra_anchors = actual_func_anchors - expected_anchors
    for anchor in sorted(missing_anchors):
        add_issue(issues, "error", "MODEL_ANCHOR_MISSING", f"Missing document anchor #{anchor}", str(model_path))
    for anchor in sorted(extra_anchors):
        add_issue(issues, "warning", "MODEL_ANCHOR_EXTRA", f"Document anchor #{anchor} is not in model", str(model_path))

    direct_edges: dict[str, set[str]] = {function_id: set() for function_id in id_set}
    model_edge_keys: set[tuple[str, str, str]] = set()
    for edge in edges:
        if not isinstance(edge, dict):
            add_issue(issues, "error", "MODEL_EDGE_INVALID", "Edge item must be a mapping", str(model_path))
            continue
        caller = str(edge.get("caller", ""))
        callee = str(edge.get("callee", ""))
        edge_type = str(edge.get("type", "direct"))
        model_edge_keys.add((caller, callee, edge_type))
        if caller not in id_set:
            add_issue(issues, "error", "MODEL_EDGE_CALLER_UNKNOWN", f"Unknown caller {caller}", str(model_path))
        if callee not in id_set:
            add_issue(issues, "error", "MODEL_EDGE_CALLEE_UNKNOWN", f"Unknown callee {callee}", str(model_path))
        if not edge.get("call_sites"):
            add_issue(issues, "error", "MODEL_EDGE_CALL_SITE_MISSING", f"{caller} -> {callee} has no call_sites", str(model_path))
        if edge_type == "direct" and caller in direct_edges:
            direct_edges[caller].add(callee)
    non_leaf_function_ids = {caller for caller, _, _ in model_edge_keys if caller in id_set}

    global_graph = model.get("global_call_graph")
    if global_graph is not None:
        if not isinstance(global_graph, dict):
            add_issue(issues, "error", "MODEL_GLOBAL_GRAPH_INVALID", "`global_call_graph` must be a mapping", str(model_path))
        else:
            layout = str(global_graph.get("layout", "LR"))
            if layout != "LR":
                add_issue(
                    issues,
                    "error",
                    "MODEL_GLOBAL_GRAPH_LAYOUT",
                    f"global_call_graph.layout must be LR, found {layout!r}",
                    str(model_path),
                )
            global_nodes = {str(item) for item in global_graph.get("nodes", []) or []}
            if global_nodes != id_set:
                add_issue(
                    issues,
                    "error",
                    "MODEL_GLOBAL_GRAPH_NODE_MISMATCH",
                    f"global_call_graph.nodes={sorted(global_nodes)} but functions={sorted(id_set)}",
                    str(model_path),
                )
            global_edges_raw = global_graph.get("edges", []) or []
            if not isinstance(global_edges_raw, list):
                add_issue(issues, "error", "MODEL_GLOBAL_GRAPH_EDGES_INVALID", "`global_call_graph.edges` must be a list", str(model_path))
            else:
                global_edge_keys: set[tuple[str, str, str]] = set()
                for item in global_edges_raw:
                    if isinstance(item, dict):
                        global_edge_keys.add(edge_key(item))
                    else:
                        add_issue(
                            issues,
                            "error",
                            "MODEL_GLOBAL_GRAPH_EDGE_INVALID",
                            "global_call_graph.edges items must be mappings",
                            str(model_path),
                        )
                if global_edge_keys != model_edge_keys:
                    add_issue(
                        issues,
                        "error",
                        "MODEL_GLOBAL_GRAPH_EDGE_MISMATCH",
                        "global_call_graph.edges must equal model edges: "
                        f"missing={sorted(edge_label(k) for k in model_edge_keys - global_edge_keys)}, "
                        f"extra={sorted(edge_label(k) for k in global_edge_keys - model_edge_keys)}",
                        str(model_path),
                    )
            scc_map: dict[str, str] = {}
            for scc in global_graph.get("sccs", []) or []:
                if not isinstance(scc, dict):
                    add_issue(issues, "error", "MODEL_GLOBAL_GRAPH_SCC_INVALID", "SCC items must be mappings", str(model_path))
                    continue
                scc_id = str(scc.get("id", ""))
                for function_id in scc.get("functions", []) or []:
                    scc_map[str(function_id)] = scc_id
            layers = global_graph.get("layers")
            if layers is not None:
                if not isinstance(layers, dict):
                    add_issue(issues, "error", "MODEL_GLOBAL_GRAPH_LAYERS_INVALID", "`global_call_graph.layers` must be a mapping", str(model_path))
                else:
                    layer_by_function: dict[str, int] = {}
                    duplicate_layer_functions: set[str] = set()
                    for layer_key, function_ids in layers.items():
                        try:
                            layer_no = int(layer_key)
                        except (TypeError, ValueError):
                            add_issue(
                                issues,
                                "error",
                                "MODEL_GLOBAL_GRAPH_LAYER_KEY_INVALID",
                                f"Layer key {layer_key!r} is not an integer",
                                str(model_path),
                            )
                            continue
                        if not isinstance(function_ids, list):
                            add_issue(
                                issues,
                                "error",
                                "MODEL_GLOBAL_GRAPH_LAYER_INVALID",
                                f"Layer {layer_key!r} must contain a list",
                                str(model_path),
                            )
                            continue
                        for function_id_raw in function_ids:
                            function_id = str(function_id_raw)
                            if function_id in layer_by_function:
                                duplicate_layer_functions.add(function_id)
                            layer_by_function[function_id] = layer_no
                    for function_id in sorted(duplicate_layer_functions):
                        add_issue(
                            issues,
                            "error",
                            "MODEL_GLOBAL_GRAPH_LAYER_DUPLICATE",
                            f"{function_id} appears in more than one global layer",
                            str(model_path),
                        )
                    missing_from_layers = id_set - set(layer_by_function)
                    extra_in_layers = set(layer_by_function) - id_set
                    if missing_from_layers:
                        add_issue(
                            issues,
                            "error",
                            "MODEL_GLOBAL_GRAPH_LAYER_MISSING",
                            f"Functions missing from global layers: {sorted(missing_from_layers)}",
                            str(model_path),
                        )
                    if extra_in_layers:
                        add_issue(
                            issues,
                            "error",
                            "MODEL_GLOBAL_GRAPH_LAYER_EXTRA",
                            f"Layer entries not in functions: {sorted(extra_in_layers)}",
                            str(model_path),
                        )
                    for caller, callee, edge_type in model_edge_keys:
                        if caller not in layer_by_function or callee not in layer_by_function:
                            continue
                        same_scc = scc_map.get(caller) and scc_map.get(caller) == scc_map.get(callee)
                        if not same_scc and layer_by_function[callee] > layer_by_function[caller]:
                            add_issue(
                                issues,
                                "error",
                                "MODEL_GLOBAL_GRAPH_LAYER_ORDER",
                                f"{edge_label((caller, callee, edge_type))}: callee layer "
                                f"{layer_by_function[callee]} is later than caller layer {layer_by_function[caller]}",
                                str(model_path),
                            )

    major_flows = model.get("major_flows", []) or []
    if not isinstance(major_flows, list):
        add_issue(issues, "error", "MODEL_MAJOR_FLOWS_INVALID", "`major_flows` must be a list", str(model_path))
    else:
        for flow in major_flows:
            if not isinstance(flow, dict):
                add_issue(issues, "error", "MODEL_MAJOR_FLOW_INVALID", "major_flows items must be mappings", str(model_path))
                continue
            flow_id = str(flow.get("id", "<unknown>"))
            flow_functions = {str(item) for item in flow.get("functions", []) or []}
            unknown_functions = flow_functions - id_set
            if unknown_functions:
                add_issue(
                    issues,
                    "error",
                    "MODEL_MAJOR_FLOW_NODE_NOT_GLOBAL",
                    f"{flow_id}: functions outside global graph: {sorted(unknown_functions)}",
                    str(model_path),
                )
            flow_edges = flow.get("edges", []) or []
            if not isinstance(flow_edges, list):
                add_issue(issues, "error", "MODEL_MAJOR_FLOW_EDGES_INVALID", f"{flow_id}: edges must be a list", str(model_path))
                continue
            for edge in flow_edges:
                if not isinstance(edge, dict):
                    add_issue(issues, "error", "MODEL_MAJOR_FLOW_EDGE_INVALID", f"{flow_id}: edge item must be a mapping", str(model_path))
                    continue
                key = edge_key(edge)
                if key not in model_edge_keys:
                    add_issue(
                        issues,
                        "error",
                        "MODEL_MAJOR_FLOW_EDGE_NOT_GLOBAL",
                        f"{flow_id}: local edge {edge_label(key)} is not in the global call graph",
                        str(model_path),
                    )

    for function_id in sorted(non_leaf_function_ids):
        function = functions_by_id.get(function_id, {})
        if function.get("requires_internal_flow_diagram") is not True:
            add_issue(
                issues,
                "error",
                "MODEL_INTERNAL_FLOW_REQUIRED_MISSING",
                f"{function_id} is a non-leaf graph node and must set requires_internal_flow_diagram: true",
                str(model_path),
            )

    for function_id, function in sorted(functions_by_id.items()):
        if function.get("requires_internal_flow_diagram") is not True:
            continue
        internal_flow = function.get("internal_flow_diagram")
        if not isinstance(internal_flow, dict):
            add_issue(
                issues,
                "error",
                "MODEL_INTERNAL_FLOW_INVALID",
                f"{function_id} requires an internal_flow_diagram mapping",
                str(model_path),
            )
            continue
        flow_id = str(internal_flow.get("id", ""))
        if not flow_id:
            add_issue(
                issues,
                "error",
                "MODEL_INTERNAL_FLOW_ID_MISSING",
                f"{function_id} requires a stable internal flow diagram id",
                str(model_path),
            )
        elif flow_id not in anchors:
            add_issue(
                issues,
                "error",
                "MODEL_INTERNAL_FLOW_ANCHOR_MISSING",
                f"{function_id} internal flow anchor #{flow_id} is missing from the document",
                str(model_path),
            )
        if internal_flow.get("split_from_complete") is True and internal_flow.get("complete") is not True:
            add_issue(
                issues,
                "error",
                "MODEL_INTERNAL_FLOW_SPLIT_WITHOUT_COMPLETE",
                f"{function_id} splits internal flow diagrams without marking a complete source graph",
                str(model_path),
            )
        for subflow in internal_flow.get("subflows", []) or []:
            subflow_anchor = str(subflow.get("id", "")) if isinstance(subflow, dict) else str(subflow)
            if subflow_anchor and subflow_anchor not in anchors:
                add_issue(
                    issues,
                    "error",
                    "MODEL_INTERNAL_SUBFLOW_ANCHOR_MISSING",
                    f"{function_id} internal subflow anchor #{subflow_anchor} is missing from the document",
                    str(model_path),
                )

    for function in functions:
        if not isinstance(function, dict) or not function.get("id"):
            continue
        function_id = str(function["id"])
        declared = {str(item) for item in function.get("direct_internal_callees", []) or []}
        edge_based = direct_edges.get(function_id, set())
        if declared != edge_based:
            add_issue(
                issues,
                "error",
                "MODEL_DIRECT_CALLEE_MISMATCH",
                f"{function_id}: direct_internal_callees={sorted(declared)} but direct edges={sorted(edge_based)}",
                str(model_path),
            )
        anchor = f"func-{function_id.lower()}"
        doc_links = documented_callees.get(anchor, set())
        model_links = {f"func-{callee.lower()}" for callee in declared}
        if anchor in actual_func_anchors and doc_links != model_links:
            add_issue(
                issues,
                "error",
                "DOC_DIRECT_CALLEE_MISMATCH",
                f"{function_id}: documented callees={sorted(doc_links)} but model callees={sorted(model_links)}",
                f"#{anchor}",
            )


def validate_trailing_whitespace(lines: Iterable[str], doc_path: Path, issues: list[Issue]) -> None:
    for index, line in enumerate(lines, start=1):
        if line.rstrip("\n").rstrip("\r").endswith((" ", "\t")):
            add_issue(issues, "warning", "TRAILING_WHITESPACE", "Trailing whitespace", f"{doc_path}:{index}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("doc", type=Path, help="Generated Markdown document to validate")
    parser.add_argument("--repo-root", type=Path, default=Path.cwd(), help="Repository root for resolving links")
    parser.add_argument("--model", type=Path, help="Optional JSON/YAML topic model")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON")
    parser.add_argument("--fail-on-warning", action="store_true", help="Exit non-zero on warnings")
    args = parser.parse_args(argv)

    issues: list[Issue] = []
    doc_path = args.doc.resolve()
    repo_root = args.repo_root.resolve()
    if not doc_path.exists():
        add_issue(issues, "error", "DOC_MISSING", "Document does not exist", str(doc_path))
    else:
        try:
            text = doc_path.read_text(encoding="utf-8")
        except OSError as exc:
            add_issue(issues, "error", "DOC_READ_FAILED", str(exc), str(doc_path))
            text = ""
        lines = text.splitlines()
        validate_trailing_whitespace(lines, doc_path, issues)
        blocks = extract_fences(lines, doc_path, issues)
        non_code_lines = mask_fenced_blocks(lines)
        non_code_text = "\n".join(non_code_lines)
        anchors = validate_anchors(non_code_text, doc_path, issues)
        validate_links(non_code_text, doc_path, repo_root, anchors, issues)
        validate_tables(non_code_lines, doc_path, issues)
        validate_global_graph_layout(lines, doc_path, issues)
        validate_mermaid(blocks, anchors, doc_path, issues)
        if args.model:
            model = load_model(args.model.resolve(), issues)
            if model is not None:
                validate_model(model, anchors, parse_documented_callees(non_code_text), args.model.resolve(), issues)

    errors = [issue for issue in issues if issue.severity == "error"]
    warnings = [issue for issue in issues if issue.severity == "warning"]
    if args.json:
        print(json.dumps({"errors": len(errors), "warnings": len(warnings), "issues": [i.as_dict() for i in issues]}, ensure_ascii=False, indent=2))
    else:
        print(f"Validation complete: {len(errors)} error(s), {len(warnings)} warning(s)")
        for issue in issues:
            print(f"[{issue.severity.upper()}] {issue.code}: {issue.message} ({issue.location})")

    if errors or (args.fail_on_warning and warnings):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
