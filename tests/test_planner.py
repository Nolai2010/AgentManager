import copy
import json
import tempfile
import unittest
from pathlib import Path

from agentmanager.models import ProbeResult, TokenUsage
from agentmanager.planner import PlanningFailed, plan_requirement
from agentmanager.provider import ProviderSettings
from agentmanager.store import RunStore
from fake_provider import FakeProvider
from helpers import clarification_payload, ready_payload


def model_response(payload):
    return {
        "choices": [{"message": {"content": json.dumps(payload, ensure_ascii=False)}}],
        "usage": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30},
    }


def strict_probe():
    return ProbeResult(
        mode="STRICT_SCHEMA",
        json_schema_supported=True,
        strict_supported=True,
        evidence="测试探测",
        probe_calls=1,
        usage=TokenUsage(input_tokens=1, output_tokens=1, total_tokens=2),
    )


def settings(server):
    return ProviderSettings(base_url=server.base_url, api_key="sk-test-secret", model="test-model")


class PlannerTests(unittest.TestCase):
    def test_three_requirements_complete_input_to_valid_contract(self):
        payloads = []
        for title, summary in (
            ("修复空输入测试", "空列表总和应为 0"),
            ("增加 CSV 导出", "报表页可导出 CSV"),
            ("重构配置读取", "保持现有 CLI 参数"),
        ):
            payload = copy.deepcopy(ready_payload())
            payload["spec"]["title"] = title
            payload["spec"]["summary"] = summary
            payloads.append(payload)
        requirements = (
            "修复 tests/test_total.py 中空列表总和应为 0 的失败测试",
            "给报表页增加导出 CSV 按钮",
            "把配置读取重构成独立模块，保持现有 CLI 参数不变",
        )
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(Path(directory))
            with FakeProvider([(200, model_response(payload)) for payload in payloads]) as server:
                for requirement, payload in zip(requirements, payloads):
                    with self.subTest(requirement=requirement):
                        record = plan_requirement(requirement, settings(server), store, probe_result=strict_probe())
                        self.assertTrue(record.validation.valid)
                        self.assertEqual(record.result.status, "ready")
                        self.assertEqual(len(record.result.tasks), 3)
                        self.assertTrue((Path(directory) / record.run_id / "tasks.md").is_file())

    def test_vague_requirement_returns_minimal_questions(self):
        with tempfile.TemporaryDirectory() as directory:
            with FakeProvider([(200, model_response(clarification_payload()))]) as server:
                record = plan_requirement(
                    "做一个智能订单流程",
                    settings(server),
                    RunStore(Path(directory)),
                    probe_result=strict_probe(),
                )
            self.assertEqual(record.result.status, "needs_clarification")
            self.assertEqual(len(record.result.questions), 1)
            self.assertEqual(record.result.tasks, [])

    def test_conflicting_input_returns_conflict_question(self):
        payload = clarification_payload()
        payload["questions"][0]["kind"] = "conflict"
        payload["questions"][0]["question"] = "需求同时要求保留日志和删除全部日志，哪一条优先？"
        with tempfile.TemporaryDirectory() as directory:
            with FakeProvider([(200, model_response(payload))]) as server:
                record = plan_requirement(
                    "保留全部日志，但不要存储任何日志",
                    settings(server),
                    RunStore(Path(directory)),
                    probe_result=strict_probe(),
                )
            self.assertEqual(record.result.questions[0].kind, "conflict")
            self.assertEqual(record.result.tasks, [])

    def test_validation_error_is_fed_back_before_second_attempt(self):
        invalid = ready_payload()
        del invalid["tasks"][0]["goal"]
        with tempfile.TemporaryDirectory() as directory:
            with FakeProvider([(200, model_response(invalid)), (200, model_response(ready_payload()))]) as server:
                record = plan_requirement(
                    "修复空输入",
                    settings(server),
                    RunStore(Path(directory)),
                    probe_result=strict_probe(),
                )
            self.assertEqual(record.attempts, 2)
            self.assertTrue(record.first_attempt_failed)
            feedback = server.requests[1]["body"]["messages"][-1]["content"]
            self.assertIn("$.tasks[0].goal", feedback)
            self.assertIn("有界修复", feedback)

    def test_third_failure_stops_and_preserves_raw_responses(self):
        invalid = ready_payload()
        del invalid["tasks"][0]["goal"]
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(Path(directory))
            with FakeProvider([(200, model_response(invalid)) for _ in range(3)]) as server:
                with self.assertRaises(PlanningFailed) as caught:
                    plan_requirement("修复空输入", settings(server), store, probe_result=strict_probe())
            record = caught.exception.record
            self.assertEqual(record.attempts, 3)
            self.assertTrue(record.repair_failed)
            self.assertEqual(len(record.raw_responses), 3)
            self.assertEqual(store.load_run(record.run_id).attempts, 3)
            self.assertEqual(len(server.requests), 3)

    def test_invalid_json_is_retried_and_raw_response_is_kept(self):
        invalid = {"choices": [{"message": {"content": "not json"}}]}
        with tempfile.TemporaryDirectory() as directory:
            with FakeProvider([(200, invalid), (200, model_response(ready_payload()))]) as server:
                record = plan_requirement(
                    "修复空输入",
                    settings(server),
                    RunStore(Path(directory)),
                    probe_result=strict_probe(),
                )
            self.assertEqual(record.attempts, 2)
            self.assertIn("not json", record.raw_responses[0])

    def test_validator_mode_puts_schema_in_user_message(self):
        probe = ProbeResult(
            mode="VALIDATOR_RETRY",
            json_schema_supported=False,
            strict_supported=False,
            evidence="测试降级",
        )
        with tempfile.TemporaryDirectory() as directory:
            with FakeProvider([(200, model_response(ready_payload()))]) as server:
                plan_requirement(
                    "修复空输入",
                    settings(server),
                    RunStore(Path(directory)),
                    probe_result=probe,
                )
            body = server.requests[0]["body"]
            self.assertNotIn("response_format", body)
            self.assertIn('"$defs"', body["messages"][-1]["content"])

    def test_probe_auth_failure_stops_before_planning(self):
        with tempfile.TemporaryDirectory() as directory:
            store = RunStore(Path(directory))
            with FakeProvider([(401, {"error": {"message": "unauthorized"}})]) as server:
                with self.assertRaises(PlanningFailed) as caught:
                    plan_requirement("修复空输入", settings(server), store)
            self.assertEqual(caught.exception.record.attempts, 0)
            self.assertIn("authentication", caught.exception.record.error)
            self.assertEqual(len(server.requests), 1)

    def test_real_probe_then_plan_selects_strict_mode(self):
        probe_payload = {
            "choices": [{"message": {"content": '{"status":"ok"}'}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        }
        with tempfile.TemporaryDirectory() as directory:
            with FakeProvider([(200, probe_payload), (200, model_response(ready_payload()))]) as server:
                record = plan_requirement("修复空输入", settings(server), RunStore(Path(directory)))
            self.assertEqual(record.mode, "STRICT_SCHEMA")
            self.assertEqual(record.probe.probe_calls, 1)
            self.assertEqual(len(server.requests), 2)

    def test_api_key_is_absent_from_every_run_file(self):
        payload = ready_payload()
        payload["spec"]["title"] = "sk-test-secret"
        with tempfile.TemporaryDirectory() as directory:
            with FakeProvider([(200, model_response(payload))]) as server:
                record = plan_requirement(
                    "需求中提到 sk-test-secret",
                    settings(server),
                    RunStore(Path(directory)),
                    probe_result=strict_probe(),
                )
            for path in (Path(directory) / record.run_id).iterdir():
                self.assertNotIn("sk-test-secret", path.read_text(encoding="utf-8"), path.name)


if __name__ == "__main__":
    unittest.main()
