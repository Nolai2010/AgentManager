import copy
import unittest

from agentmanager.validator import (
    error_feedback,
    unexpected_field_rate,
    validate_planning_payload,
)
from helpers import clarification_payload, ready_payload


class ValidatorTests(unittest.TestCase):
    def test_valid_ready_result_passes(self):
        report, result = validate_planning_payload(ready_payload())
        self.assertTrue(report.valid)
        self.assertIsNotNone(result)
        self.assertEqual(report.issues, [])

    def test_valid_clarification_result_passes(self):
        report, result = validate_planning_payload(clarification_payload())
        self.assertTrue(report.valid)
        self.assertEqual(result.status, "needs_clarification")

    def test_ready_requires_three_to_eight_tasks(self):
        payload = ready_payload()
        payload["tasks"] = payload["tasks"][:2]
        report, result = validate_planning_payload(payload)
        self.assertFalse(report.valid)
        self.assertIsNone(result)
        self.assertIn("ready_task_count", [issue.code for issue in report.issues])

    def test_ready_cannot_contain_blocking_questions(self):
        payload = ready_payload()
        payload["questions"] = clarification_payload()["questions"]
        report, _ = validate_planning_payload(payload)
        self.assertIn("ready_questions", [issue.code for issue in report.issues])

    def test_clarification_requires_questions(self):
        payload = clarification_payload()
        payload["questions"] = []
        report, _ = validate_planning_payload(payload)
        self.assertIn("clarification_questions", [issue.code for issue in report.issues])

    def test_clarification_cannot_create_tasks(self):
        payload = clarification_payload()
        payload["tasks"] = ready_payload()["tasks"]
        report, _ = validate_planning_payload(payload)
        self.assertIn("clarification_tasks", [issue.code for issue in report.issues])

    def test_requirement_ids_must_be_unique(self):
        payload = ready_payload()
        payload["spec"]["requirements"][1]["id"] = "R01"
        report, _ = validate_planning_payload(payload)
        self.assertIn("duplicate_requirement", [issue.code for issue in report.issues])

    def test_dependency_must_exist(self):
        payload = ready_payload()
        payload["tasks"][0]["depends_on"] = ["T08"]
        report, _ = validate_planning_payload(payload)
        self.assertIn("unknown_dependency", [issue.code for issue in report.issues])

    def test_dependency_cycle_is_rejected(self):
        payload = ready_payload()
        payload["tasks"][0]["depends_on"] = ["T03"]
        report, _ = validate_planning_payload(payload)
        self.assertIn("dependency_cycle", [issue.code for issue in report.issues])

    def test_every_requirement_needs_task_coverage(self):
        payload = ready_payload()
        for task in payload["tasks"]:
            task["requirement_ids"] = ["R01"]
        report, _ = validate_planning_payload(payload)
        self.assertIn("uncovered_requirement", [issue.code for issue in report.issues])

    def test_generic_acceptance_criterion_is_rejected(self):
        payload = ready_payload()
        payload["tasks"][0]["acceptance_criteria"][0] = "功能应该合理可用"
        report, _ = validate_planning_payload(payload)
        self.assertIn("acceptance_not_decidable", [issue.code for issue in report.issues])

    def test_validation_working_directory_must_be_relative(self):
        payload = ready_payload()
        payload["tasks"][0]["validation"][0]["cwd"] = "../outside"
        report, _ = validate_planning_payload(payload)
        self.assertIn("unsafe_validation_cwd", [issue.code for issue in report.issues])

    def test_unexpected_field_rate_counts_extra_keys(self):
        payload = copy.deepcopy(ready_payload())
        before = unexpected_field_rate(payload)
        payload["tasks"][0]["unexpected"] = 1
        after = unexpected_field_rate(payload)
        self.assertEqual(before, 0.0)
        self.assertGreater(after, before)

    def test_schema_error_feedback_uses_array_index_path(self):
        payload = ready_payload()
        del payload["tasks"][0]["goal"]
        report, _ = validate_planning_payload(payload)
        self.assertEqual(report.issues[0].path, "$.tasks[0].goal")

    def test_error_feedback_contains_path_and_message(self):
        payload = ready_payload()
        payload["tasks"][0]["depends_on"] = ["T08"]
        report, _ = validate_planning_payload(payload)
        feedback = error_feedback(report)
        self.assertIn("$.tasks[0].depends_on[0]", feedback)
        self.assertIn("unknown_dependency", feedback)


if __name__ == "__main__":
    unittest.main()
