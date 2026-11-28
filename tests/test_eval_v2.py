import json
import tempfile
import unittest
from pathlib import Path

from agentmanager.eval import aggregate_runs, load_suite
from agentmanager.store import RunStore


ROOT = Path(__file__).resolve().parents[1]


class EvalV2Tests(unittest.TestCase):
    def test_v2_suite_has_32_versioned_cases(self):
        suite = load_suite(ROOT / "eval" / "cases" / "v2.json")
        self.assertEqual(suite.schema_version, "2.0")
        self.assertEqual(suite.rubric_version, "2.0")
        self.assertEqual(len(suite.cases), 32)
        self.assertEqual(len({case.id for case in suite.cases}), 32)
        self.assertTrue(all(case.expected_task_type for case in suite.cases))
        self.assertTrue(all(case.expect_clarification is not None for case in suite.cases))
        text = json.dumps(suite.model_dump(), ensure_ascii=False)
        for forbidden in ("sk-", "JunYa", "D:\\Agents", "api_key="):
            self.assertNotIn(forbidden, text)

    def test_aggregate_reports_rates_distribution_and_small_sample_notice(self):
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(Path(directory))
            run_ids = []
            for index, validation in enumerate(("NOT_RUN", "PASSED", "FAILED")):
                record = store.create("同一需求", "https://example.com/v1", f"model-{index}")
                run_ids.append(record.run_id)
                metrics = {
                    "agent_type": "fake",
                    "tasks": [
                        {
                            "scope_violation": index == 0,
                            "merge_conflict": index == 1,
                            "validation_status": validation,
                            "structural_drift": index == 2,
                            "intent_review_required": index == 2,
                            "execution_pass": False,
                            "human_edit_minutes": index + 1,
                        }
                    ],
                }
                (Path(directory) / record.run_id / "metrics.json").write_text(json.dumps(metrics), encoding="utf-8")
            aggregate = aggregate_runs(Path(directory), run_ids)
            self.assertEqual(aggregate["run_count"], 3)
            self.assertAlmostEqual(aggregate["scope_violation_rate"], 1 / 3)
            self.assertAlmostEqual(aggregate["merge_conflict_rate"], 1 / 3)
            self.assertEqual(aggregate["validation_distribution"], {"NOT_RUN": 1, "PASSED": 1, "FAILED": 1, "ERROR": 0})
            self.assertEqual(aggregate["human_edit_minutes_mean"], 2.0)
            self.assertEqual(aggregate["human_edit_minutes_median"], 2.0)
            self.assertIn("小样本", aggregate["small_sample_notice"])


if __name__ == "__main__":
    unittest.main()
