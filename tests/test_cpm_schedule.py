import json
import os
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from cpm_schedule import ScheduleError, analyze_schedule, format_text


SAMPLE = [
    {"id": "A", "name": "Define scope", "duration": 2, "predecessors": []},
    {"id": "B", "name": "Draft design", "duration": 3, "predecessors": [{"id": "A", "type": "FS"}]},
    {"id": "C", "name": "Site prep", "duration": 2, "predecessors": [{"id": "A", "type": "SS", "lag": 1}]},
    {"id": "D", "name": "Build", "duration": 4, "predecessors": [{"id": "B", "type": "FS"}, {"id": "C", "type": "FS"}]},
    {"id": "E", "name": "Review", "duration": 2, "predecessors": ["D"]},
]


class ScheduleAnalysisTest(unittest.TestCase):
    def test_forward_backward_float_and_critical_path(self):
        result = analyze_schedule(SAMPLE, project_weeks=11)
        self.assertEqual(result["project_duration_weeks"], 11)
        self.assertEqual(result["calculated_duration_weeks"], 11)
        self.assertEqual(result["critical_path_ids"], ["A", "B", "D", "E"])

        by_id = {t["id"]: t for t in result["tasks"]}
        self.assertEqual((by_id["A"]["es"], by_id["A"]["ef"]), (1, 2))
        self.assertEqual((by_id["B"]["es"], by_id["B"]["ef"]), (3, 5))
        self.assertEqual((by_id["C"]["es"], by_id["C"]["ef"]), (2, 3))
        self.assertEqual((by_id["D"]["es"], by_id["D"]["ef"]), (6, 9))
        self.assertEqual((by_id["E"]["es"], by_id["E"]["ef"]), (10, 11))

        self.assertEqual(by_id["C"]["total_float"], 2)
        self.assertEqual(by_id["C"]["free_float"], 2)
        self.assertFalse(by_id["C"]["is_critical"])
        for task_id in ("A", "B", "D", "E"):
            self.assertEqual(by_id[task_id]["total_float"], 0)
            self.assertTrue(by_id[task_id]["is_critical"])

    def test_relations_ss_ff_sf(self):
        tasks = [
            {"id": "A", "duration": 3, "predecessors": []},
            {"id": "B", "duration": 2, "predecessors": [{"id": "A", "type": "SS", "lag": 1}]},
            {"id": "C", "duration": 2, "predecessors": [{"id": "A", "type": "FF", "lag": 2}]},
            {"id": "D", "duration": 1, "predecessors": [{"id": "A", "type": "SF", "lag": 1}]},
        ]
        result = analyze_schedule(tasks)
        by_id = {t["id"]: t for t in result["tasks"]}
        self.assertEqual((by_id["B"]["es"], by_id["B"]["ef"]), (2, 3))
        self.assertEqual((by_id["C"]["es"], by_id["C"]["ef"]), (4, 5))
        self.assertEqual((by_id["D"]["es"], by_id["D"]["ef"]), (2, 2))
        self.assertEqual(result["project_duration_weeks"], 5)

    def test_project_weeks_extends_deadline(self):
        tasks = [{"id": "A", "duration": 2, "predecessors": []}]
        result = analyze_schedule(tasks, project_weeks=6)
        self.assertEqual(result["project_duration_weeks"], 6)
        self.assertEqual(result["tasks"][0]["total_float"], 4)
        self.assertEqual(result["tasks"][0]["free_float"], 4)

    def test_invalid_input_and_cycle(self):
        with self.assertRaises(ScheduleError):
            analyze_schedule([])
        with self.assertRaises(ScheduleError):
            analyze_schedule([{"id": "A", "duration": 0}])
        with self.assertRaises(ScheduleError):
            analyze_schedule([{"id": "A", "duration": 1, "predecessors": ["B"]}])
        cycle = [
            {"id": "A", "duration": 1, "predecessors": ["B"]},
            {"id": "B", "duration": 1, "predecessors": ["A"]},
        ]
        with self.assertRaises(ScheduleError):
            analyze_schedule(cycle)

    def test_text_output_contains_critical_path(self):
        text = format_text(analyze_schedule(SAMPLE))
        self.assertIn("Critical path    : A -> B -> D -> E", text)
        self.assertIn("Project duration : 11 week(s)", text)

    def test_cli_json_and_error_exit(self):
        sample_path = os.path.join(ROOT, "examples", "sample-schedule.json")
        proc = subprocess.run(
            [sys.executable, os.path.join(ROOT, "cpm_schedule.py"), sample_path, "--json"],
            capture_output=True, text=True, check=True,
        )
        data = json.loads(proc.stdout)
        self.assertEqual(data["critical_path_ids"], ["A", "B", "D", "E"])

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump({"tasks": [{"id": "A", "duration": 1, "predecessors": ["Z"]}]}, handle)
            bad_path = handle.name
        try:
            proc = subprocess.run(
                [sys.executable, os.path.join(ROOT, "cpm_schedule.py"), bad_path],
                capture_output=True, text=True,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("ERROR:", proc.stderr)
        finally:
            os.unlink(bad_path)


if __name__ == "__main__":
    unittest.main()
