# CPM Schedule Engine

**Run a Critical Path Method (CPM) schedule from one JSON file — no spreadsheet, no project software, no dependencies.** `cpm-schedule-engine` calculates early and late dates, total float, free float, and the critical path with a small pure-Python engine and CLI.

## At a glance

- **What it is:** a zero-dependency Python CPM engine and command-line tool for project schedules.
- **Who it is for:** project planners, students, developers, and AI agents that need a repeatable critical-path calculation from plain JSON.
- **Input:** a JSON file with tasks, durations in weeks, optional `project_weeks`, and predecessor links (`FS`, `SS`, `FF`, `SF` with integer lag).
- **Output:** a readable table or JSON with ES, EF, LS, LF, total float, free float, critical tasks, and the critical path.
- **Requirements:** Python 3.9 or newer. No install step and no third-party packages.
- **Run command:** `python cpm_schedule.py examples/sample-schedule.json`
- **License:** MIT.
- **Limits:** discrete weekly calendar only; single-project schedules; deterministic dependency rules; it does not replace full scheduling software.

## Why this exists

Small schedule checks should be quick to repeat. Instead of clicking through a large planner, keep the schedule in versioned JSON and run one command. The engine does the forward and backward pass, shows which tasks have slack, and prints the critical path. Because the input and output are plain text, the result is easy to review, test, and feed to other tools or AI agents.

## Quick start

```bash
python cpm_schedule.py examples/sample-schedule.json
python cpm_schedule.py examples/sample-schedule.json --json
```

Example output:

```text
Project duration : 11 week(s)
Critical path    : A -> B -> D -> E

ID      Name                   Dur  ES  EF  LS  LF  TF  FF  Critical
----------------------------------------------------------------------
A       Define scope             2   1   2   1   2   0   0  yes
C       Site prep                2   2   3   4   5   2   2  no
B       Draft design             3   3   5   3   5   0   0  yes
D       Build                    4   6   9   6   9   0   0  yes
E       Review                   2  10  11  10  11   0   0  yes
```

## Input format

```json
{
  "project_weeks": 11,
  "tasks": [
    {"id": "A", "name": "Define scope", "duration": 2, "predecessors": []},
    {"id": "B", "name": "Draft design", "duration": 3, "predecessors": [{"id": "A", "type": "FS", "lag": 0}]},
    {"id": "C", "name": "Site prep", "duration": 2, "predecessors": [{"id": "A", "type": "SS", "lag": 1}]},
    {"id": "D", "name": "Build", "duration": 4, "predecessors": [{"id": "B", "type": "FS"}, {"id": "C", "type": "FS"}]}
  ]
}
```

- `duration` is a positive integer in weeks; weeks are inclusive (duration 2 starting at week 1 ends at week 2).
- `predecessors` accepts an object `{"id": ..., "type": ..., "lag": ...}` or a plain task ID string (default `FS`, lag `0`).
- Relationship types: `FS` (finish-to-start), `SS` (start-to-start), `FF` (finish-to-finish), `SF` (start-to-finish).
- `project_weeks` is optional. If omitted, the calculated duration is used; if provided, the schedule uses the longer value as the project deadline.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Schedule calculated successfully |
| `1` | Invalid input, unknown predecessor, cycle, or file error |
| `2` | Command-line usage error |

## Run the tests

```bash
python -m unittest discover -s tests -v
```

## Limits

- Uses a discrete weekly calendar, not a day-level or working-day calendar with holidays.
- Handles one project at a time; it does not level resources or optimize cost.
- Negative float and project constraints beyond `project_weeks` are not modeled.
- Float values assume all dependency links are valid and the network has no cycles.

## License

MIT. See `LICENSE`.
