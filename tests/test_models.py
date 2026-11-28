import unittest

from pydantic import ValidationError

from agentmanager.models import PlanningResult, planning_json_schema
from helpers import clarification_payload, ready_payload


class PlanningResultTests(unittest.TestCase):
    def test_rejects_unknown_top_level_field(self):
        payload = ready_payload()
        payload["surprise"] = True
        with self.assertRaises(ValidationError):
            PlanningResult.model_validate(payload)

    def test_rejects_unknown_task_field(self):
        payload = ready_payload()
        payload["tasks"][0]["priority"] = "high"
        with self.assertRaises(ValidationError):
            PlanningResult.model_validate(payload)

    def test_status_is_a_literal_enum(self):
        payload = ready_payload()
        payload["status"] = "probably_ready"
        with self.assertRaises(ValidationError):
            PlanningResult.model_validate(payload)

    def test_acceptance_criteria_require_three_to_seven_items(self):
        for count in (2, 8):
            with self.subTest(count=count):
                payload = ready_payload()
                payload["tasks"][0]["acceptance_criteria"] = ["条件"] * count
                with self.assertRaises(ValidationError):
                    PlanningResult.model_validate(payload)

    def test_tasks_reject_more_than_eight_items(self):
        payload = ready_payload()
        payload["tasks"] = [payload["tasks"][0]] * 9
        with self.assertRaises(ValidationError):
            PlanningResult.model_validate(payload)

    def test_depends_on_is_required(self):
        payload = ready_payload()
        del payload["tasks"][0]["depends_on"]
        with self.assertRaises(ValidationError):
            PlanningResult.model_validate(payload)

    def test_clarification_result_parses(self):
        result = PlanningResult.model_validate(clarification_payload())
        self.assertEqual(result.status, "needs_clarification")
        self.assertEqual(result.tasks, [])

    def test_generated_schema_closes_objects_and_exposes_enums(self):
        schema = planning_json_schema()
        self.assertFalse(schema["additionalProperties"])
        self.assertEqual(schema["properties"]["status"]["enum"], ["ready", "needs_clarification"])
        for definition in schema["$defs"].values():
            if definition.get("type") == "object":
                self.assertFalse(definition.get("additionalProperties", True))


if __name__ == "__main__":
    unittest.main()
