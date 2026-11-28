import copy
import csv
import json
import tempfile
import unittest
from pathlib import Path

from agentmanager.eval import compare_runs, evaluate_record, load_suite, run_eval, token_cost
from agentmanager.models import ProbeResult, TokenUsage
from agentmanager.planner import PlanningFailed
from agentmanager.provider import ProviderSettings
from agentmanager.store import RunStore
from agentmanager.validator import validate_planning_payload
from fake_provider import FakeProvider
from helpers import clarification_payload, ready_payload


ROOT = Path(__file__).resolve().parents[1]


def response(payload):
    return {
        "choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
    }


def settings(server):
    return ProviderSettings(
        base_url=server.base_url,
        api_key="sk-eval-secret",
        model="test-model",
        input_price_per_million=1.0,
        output_price_per_million=2.0,
    )


def probe():
    return ProbeResult(
        mode="STRICT_SCHEMA",
        json_schema_supported=True,
        strict_supported=True,
        evidence="测试探测",
        probe_calls=1,
        usage=TokenUsage(input_tokens=10, output_tokens=5, total_tokens=15),
    )


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


class EvalTests(unittest.TestCase):
    def test_repository_suite_has_eight_desensitized_cases(self):
        suite = load_suite(ROOT / "eval" / "cases" / "v1.json")
        self.assertEqual(len(suite.cases), 8)
        self.assertEqual(len({case.id for case in suite.cases}), 8)
        text = json.dumps(suite.model_dump(), ensure_ascii=False)
        for forbidden in ("sk-", "JunYa", "D:\\Agents", "api_key="):
            self.assertNotIn(forbidden, text)
        self.assertIn("needs_clarification", {case.expected_status for case in suite.cases})

    def test_token_cost_is_calculated_from_usage_and_prices(self):
        provider = ProviderSettings(
            base_url="http://127.0.0.1:1/v1",
            api_key="secret",
            model="test",
            input_price_per_million=1.0,
            output_price_per_million=2.0,
        )
        usage = TokenUsage(input_tokens=1_000_000, output_tokens=2_000_000, total_tokens=3_000_000)
        self.assertEqual(token_cost(usage, provider), 5.0)

    def test_missing_usage_is_unknown_not_zero(self):
        provider = ProviderSettings(base_url="http://127.0.0.1:1/v1", api_key="secret", model="test")
        self.assertEqual(token_cost(TokenUsage(), provider), "unknown")

    def test_evaluate_record_checks_status_terms_and_first_attempt(self):
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(Path(directory))
            record = store.create("修复空输入", "http://127.0.0.1:1/v1", "test")
            report, result = validate_planning_payload(ready_payload())
            record.result = result
            record.validation = report
            record.attempts = 1
            record.usage = TokenUsage(input_tokens=100, output_tokens=50, total_tokens=150)
            case = load_suite(ROOT / "eval" / "cases" / "v1.json").cases[0]
            provider = ProviderSettings(
                base_url="http://127.0.0.1:1/v1",
                api_key="secret",
                model="test",
                input_price_per_million=1.0,
                output_price_per_million=2.0,
            )
            row = evaluate_record(case, record, provider)
            self.assertTrue(row["automatic_passed"])
            self.assertTrue(row["first_attempt_passed"])
            self.assertAlmostEqual(row["token_cost"], 0.0002)
            record.attempts = 2
            self.assertFalse(evaluate_record(case, record, provider)["first_attempt_passed"])

    def test_run_eval_writes_csv_summary_and_case_runs(self):
        suite_payload = {
            "schema_version": "1.0",
            "name": "测试集",
            "review_guide": ["核对需求覆盖"],
            "cases": [
                {"id": "E01", "category": "bugfix", "request": "修复空输入", "expected_status": "ready", "required_terms": ["空输入"], "review_notes": "查看边界条件"},
                {"id": "E02", "category": "feature", "request": "增加导出", "expected_status": "ready", "required_terms": [], "review_notes": "查看验收条件"},
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            suite_path = root / "suite.json"
            suite_path.write_text(json.dumps(suite_payload, ensure_ascii=False), encoding="utf-8")
            with FakeProvider([(200, response(ready_payload())), (200, response(ready_payload()))]) as server:
                summary = run_eval(suite_path, root / "out", settings(server), probe_result=probe())
            rows = read_csv(root / "out" / "results.csv")
            self.assertEqual(len(rows), 2)
            self.assertEqual(summary["first_pass_rate"], 1.0)
            self.assertEqual(summary["mode"], "STRICT_SCHEMA")
            self.assertEqual(len(list((root / "out" / "cases").glob("*/*/run.json"))), 2)
            self.assertNotIn("sk-eval-secret", (root / "out" / "results.csv").read_text(encoding="utf-8"))

    def test_failed_case_is_recorded_without_stopping_other_cases(self):
        invalid = ready_payload()
        del invalid["tasks"][0]["goal"]
        suite_payload = {
            "schema_version": "1.0",
            "name": "失败测试",
            "review_guide": [],
            "cases": [
                {"id": "E01", "category": "bugfix", "request": "修复空输入", "expected_status": "ready", "required_terms": [], "review_notes": ""},
                {"id": "E02", "category": "feature", "request": "增加导出", "expected_status": "ready", "required_terms": [], "review_notes": ""},
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            suite_path = root / "suite.json"
            suite_path.write_text(json.dumps(suite_payload), encoding="utf-8")
            with FakeProvider(
                [(200, response(invalid)) for _ in range(3)] + [(200, response(ready_payload()))]
            ) as server:
                summary = run_eval(suite_path, root / "out", settings(server), probe_result=probe())
            rows = read_csv(root / "out" / "results.csv")
            self.assertEqual(rows[0]["actual_status"], "error")
            self.assertIn("三次", rows[0]["error"])
            self.assertEqual(rows[1]["actual_status"], "ready")
            self.assertEqual(summary["first_pass_rate"], 0.5)

    def test_split_secret_is_absent_from_csv_after_provider_failure(self):
        suite_payload = {
            "schema_version": "1.0",
            "name": "脱敏测试",
            "review_guide": [],
            "cases": [
                {"id": "E01", "category": "bugfix", "request": "修复空输入", "expected_status": "ready", "required_terms": [], "review_notes": ""}
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            suite_path = root / "suite.json"
            suite_path.write_text(json.dumps(suite_payload), encoding="utf-8")
            with FakeProvider([(401, {"error": {"message": "bad sk-sp lit-secret"}})]) as server:
                provider = ProviderSettings(base_url=server.base_url, api_key="sk-split-secret", model="test-model")
                run_eval(suite_path, root / "out", provider, probe_result=probe())
            csv_text = (root / "out" / "results.csv").read_text(encoding="utf-8")
            self.assertNotIn("sk-sp", csv_text)
            self.assertNotIn("lit-secret", csv_text)

    def test_rerun_preserves_manual_review_columns(self):
        suite_payload = {
            "schema_version": "1.0",
            "name": "评审测试",
            "review_guide": [],
            "cases": [
                {"id": "E01", "category": "bugfix", "request": "修复空输入", "expected_status": "ready", "required_terms": [], "review_notes": ""}
            ],
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            suite_path = root / "suite.json"
            suite_path.write_text(json.dumps(suite_payload), encoding="utf-8")
            output = root / "out"
            output.mkdir()
            (output / "results.csv").write_text(
                "case_id,manual_minutes,human_passed\nE01,3.5,通过\n", encoding="utf-8"
            )
            with FakeProvider([(200, response(ready_payload()))]) as server:
                run_eval(suite_path, output, settings(server), probe_result=probe())
            row = read_csv(output / "results.csv")[0]
            self.assertEqual(row["manual_minutes"], "3.5")
            self.assertEqual(row["human_passed"], "通过")

    def test_compare_runs_requires_same_requirement_and_returns_all_metrics(self):
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(Path(directory))
            first = store.create("同一需求", "https://example.com/v1", "model-a")
            second = store.create("同一需求", "https://example.com/v1", "model-b")
            for record, model in ((first, "model-a"), (second, "model-b")):
                (Path(directory) / record.run_id / "metrics.json").write_text(
                    json.dumps({"model_id": model, "tasks": [{"execution_pass": False}]}), encoding="utf-8"
                )
            comparison = compare_runs(Path(directory), first.run_id, second.run_id)
            self.assertTrue(comparison["same_requirement"])
            self.assertEqual(comparison["run_a"]["model_id"], "model-a")
            self.assertEqual(comparison["run_b"]["model_id"], "model-b")
            self.assertFalse(comparison["run_a"]["tasks"][0]["execution_pass"])

    def test_clarification_case_can_pass_status_check(self):
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(Path(directory))
            record = store.create("优化订单", "http://127.0.0.1:1/v1", "test")
            report, result = validate_planning_payload(clarification_payload())
            record.result = result
            record.validation = report
            case = copy.deepcopy(load_suite(ROOT / "eval" / "cases" / "v1.json").cases[3])
            case.required_terms = ["已发货订单"]
            provider = ProviderSettings(base_url="http://127.0.0.1:1/v1", api_key="secret", model="test")
            row = evaluate_record(case, record, provider)
            self.assertTrue(row["automatic_passed"])


if __name__ == "__main__":
    unittest.main()
