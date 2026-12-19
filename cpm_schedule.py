#!/usr/bin/env python3
"""Critical Path Method (CPM) schedule engine and CLI.

Pure Python standard library. Reads a JSON schedule, runs a forward and
backward pass on a discrete week calendar, and reports early/late dates,
total/free float, and the critical path.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict, Iterable, List, Optional, Tuple

RELATION_TYPES = ("FS", "SS", "FF", "SF")


class ScheduleError(ValueError):
    """Raised when a schedule input is invalid."""


def _as_positive_int(value: Any, field: str, task_id: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ScheduleError(f"Task {task_id!r}: {field} must be a positive integer.")
    return value


def _as_int(value: Any, field: str, task_id: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ScheduleError(f"Task {task_id!r}: {field} must be an integer.")
    return value


def _normalize_tasks(tasks: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not isinstance(tasks, list) or not tasks:
        raise ScheduleError("'tasks' must be a non-empty list.")

    normalized: List[Dict[str, Any]] = []
    seen = set()
    for raw in tasks:
        if not isinstance(raw, dict):
            raise ScheduleError("Each task must be an object.")
        task_id = raw.get("id")
        if not isinstance(task_id, str) or not task_id.strip():
            raise ScheduleError("Each task needs a non-empty string 'id'.")
        task_id = task_id.strip()
        if task_id in seen:
            raise ScheduleError(f"Duplicate task id: {task_id!r}.")
        seen.add(task_id)
        duration = _as_positive_int(raw.get("duration", raw.get("duration_weeks")), "duration", task_id)
        name = raw.get("name") or task_id
        if not isinstance(name, str):
            raise ScheduleError(f"Task {task_id!r}: name must be a string.")
        preds_raw = raw.get("predecessors") or []
        if not isinstance(preds_raw, list):
            raise ScheduleError(f"Task {task_id!r}: predecessors must be a list.")
        preds: List[Dict[str, Any]] = []
        for entry in preds_raw:
            if isinstance(entry, str):
                pred_id, rel, lag = entry, "FS", 0
            elif isinstance(entry, dict):
                pred_id = entry.get("id", entry.get("item_id"))
                rel = str(entry.get("type", "FS")).upper()
                lag = _as_int(entry.get("lag", 0), "lag", task_id)
            else:
                raise ScheduleError(f"Task {task_id!r}: invalid predecessor entry.")
            if not isinstance(pred_id, str) or pred_id not in seen:
                # A predecessor may appear later in the list; check again below.
                if not isinstance(pred_id, str) or not pred_id.strip():
                    raise ScheduleError(f"Task {task_id!r}: predecessor id must be a string.")
            if rel not in RELATION_TYPES:
                raise ScheduleError(
                    f"Task {task_id!r}: unknown relation type {rel!r}. Use one of {', '.join(RELATION_TYPES)}."
                )
            preds.append({"id": str(pred_id).strip(), "type": rel, "lag": lag})
        normalized.append({
            "id": task_id,
            "name": name,
            "duration": duration,
            "predecessors": preds,
        })

    ids = {t["id"] for t in normalized}
    for task in normalized:
        for pred in task["predecessors"]:
            if pred["id"] not in ids:
                raise ScheduleError(
                    f"Task {task['id']!r}: unknown predecessor {pred['id']!r}."
                )
            if pred["id"] == task["id"]:
                raise ScheduleError(f"Task {task['id']!r} cannot depend on itself.")
    return normalized


def _forward_pass(tasks: List[Dict[str, Any]]) -> Tuple[Dict[str, List[Tuple[str, str, int]]], int]:
    by_id = {t["id"]: t for t in tasks}
    successors: Dict[str, List[Tuple[str, str, int]]] = {t["id"]: [] for t in tasks}
    indegree: Dict[str, int] = {t["id"]: 0 for t in tasks}
    for task in tasks:
        for pred in task["predecessors"]:
            successors[pred["id"]].append((task["id"], pred["type"], pred["lag"]))
            indegree[task["id"]] += 1

    for task in tasks:
        task["es"] = 1
        task["ef"] = task["duration"]

    queue = [t["id"] for t in tasks if indegree[t["id"]] == 0]
    processed = 0
    while queue:
        current_id = queue.pop(0)
        processed += 1
        current = by_id[current_id]
        for succ_id, rel, lag in successors[current_id]:
            succ = by_id[succ_id]
            dur = succ["duration"]
            if rel == "FS":
                candidate_es = current["ef"] + 1 + lag
            elif rel == "SS":
                candidate_es = current["es"] + lag
            elif rel == "FF":
                candidate_es = current["ef"] + lag - dur + 1
            else:  # SF
                candidate_es = current["es"] + lag - dur + 1
            if candidate_es > succ["es"]:
                succ["es"] = candidate_es
                succ["ef"] = candidate_es + dur - 1
            indegree[succ_id] -= 1
            if indegree[succ_id] == 0:
                queue.append(succ_id)

    if processed != len(tasks):
        raise ScheduleError("Dependency cycle detected. Remove the circular predecessor link.")
    max_ef = max(t["ef"] for t in tasks)
    return successors, max_ef


def _backward_pass(tasks: List[Dict[str, Any]], project_duration: int) -> None:
    by_id = {t["id"]: t for t in tasks}
    outdegree: Dict[str, int] = {t["id"]: 0 for t in tasks}
    for task in tasks:
        for pred in task["predecessors"]:
            outdegree[pred["id"]] += 1

    queue = [t["id"] for t in tasks if outdegree[t["id"]] == 0]
    for task_id in queue:
        task = by_id[task_id]
        task["lf"] = project_duration
        task["ls"] = project_duration - task["duration"] + 1

    while queue:
        current_id = queue.pop(0)
        current = by_id[current_id]
        for pred in current["predecessors"]:
            pred_task = by_id[pred["id"]]
            rel = pred["type"]
            lag = pred["lag"]
            pred_dur = pred_task["duration"]
            if rel == "FS":
                candidate_lf = current["ls"] - 1 - lag
            elif rel == "SS":
                candidate_lf = current["ls"] - lag + pred_dur - 1
            elif rel == "FF":
                candidate_lf = current["lf"] - lag
            else:  # SF
                candidate_lf = current["lf"] - lag + pred_dur - 1

            if "lf" not in pred_task or candidate_lf < pred_task["lf"]:
                pred_task["lf"] = candidate_lf
                pred_task["ls"] = candidate_lf - pred_dur + 1

            outdegree[pred_task["id"]] -= 1
            if outdegree[pred_task["id"]] == 0:
                queue.append(pred_task["id"])


def analyze_schedule(tasks: List[Dict[str, Any]], project_weeks: Optional[int] = None) -> Dict[str, Any]:
    """Analyze a CPM schedule and return dates, float, and the critical path.

    Weeks are discrete and inclusive: a task with duration 2 starting at week 1
    finishes at week 2. Supported relations: FS, SS, FF, SF with integer lag.
    """
    normalized = _normalize_tasks(tasks)
    if project_weeks is not None:
        if isinstance(project_weeks, bool) or not isinstance(project_weeks, int) or project_weeks < 1:
            raise ScheduleError("'project_weeks' must be a positive integer when provided.")

    successors, calculated_duration = _forward_pass(normalized)
    project_duration = max(calculated_duration, project_weeks or calculated_duration)
    _backward_pass(normalized, project_duration)

    by_id = {t["id"]: t for t in normalized}
    rows = []
    for task in normalized:
        total_float = task["ls"] - task["es"]
        gaps = []
        for succ_id, rel, lag in successors[task["id"]]:
            succ = by_id[succ_id]
            if rel == "FS":
                gaps.append(succ["es"] - task["ef"] - 1 - lag)
            elif rel == "SS":
                gaps.append(succ["es"] - task["es"] - lag)
            elif rel == "FF":
                gaps.append(succ["ef"] - task["ef"] - lag)
            else:  # SF
                gaps.append(succ["ef"] - task["es"] - lag)
        free_float = min(gaps) if gaps else project_duration - task["ef"]
        free_float = max(0, free_float)
        task["total_float"] = total_float
        task["free_float"] = free_float
        task["is_critical"] = total_float == 0
        rows.append(task)

    rows.sort(key=lambda t: (t["es"], t["id"]))
    critical_ids = [t["id"] for t in rows if t["is_critical"]]

    return {
        "project_duration_weeks": project_duration,
        "calculated_duration_weeks": calculated_duration,
        "critical_path_count": len(critical_ids),
        "critical_path_ids": critical_ids,
        "tasks": [
            {
                "id": t["id"],
                "name": t["name"],
                "duration_weeks": t["duration"],
                "es": t["es"],
                "ef": t["ef"],
                "ls": t["ls"],
                "lf": t["lf"],
                "total_float": t["total_float"],
                "free_float": t["free_float"],
                "is_critical": t["is_critical"],
            }
            for t in rows
        ],
    }


def load_schedule(path: str) -> Tuple[List[Dict[str, Any]], Optional[int]]:
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except FileNotFoundError as exc:
        raise ScheduleError(f"File not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ScheduleError(f"Invalid JSON in {path}: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ScheduleError("Schedule JSON must be an object with a 'tasks' list.")
    return data.get("tasks"), data.get("project_weeks")


def format_text(result: Dict[str, Any]) -> str:
    lines = [
        f"Project duration : {result['project_duration_weeks']} week(s)",
        f"Critical path    : {' -> '.join(result['critical_path_ids']) or 'none'}",
        "",
        f"{'ID':<8}{'Name':<22}{'Dur':>4}{'ES':>4}{'EF':>4}{'LS':>4}{'LF':>4}{'TF':>4}{'FF':>4}  Critical",
        "-" * 70,
    ]
    for task in result["tasks"]:
        name = task["name"][:20]
        lines.append(
            f"{task['id']:<8}{name:<22}{task['duration_weeks']:>4}"
            f"{task['es']:>4}{task['ef']:>4}{task['ls']:>4}{task['lf']:>4}"
            f"{task['total_float']:>4}{task['free_float']:>4}  {'yes' if task['is_critical'] else 'no'}"
        )
    return "\n".join(lines)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run a CPM schedule analysis on a JSON file and print the critical path."
    )
    parser.add_argument("input", help="Path to a schedule JSON file.")
    parser.add_argument("--json", action="store_true", help="Print the result as JSON.")
    args = parser.parse_args(argv)
    try:
        tasks, project_weeks = load_schedule(args.input)
        result = analyze_schedule(tasks, project_weeks)
    except ScheduleError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2) if args.json else format_text(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
