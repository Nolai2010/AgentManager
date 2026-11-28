import unittest

from agentmanager.models import PlanningResult
from agentmanager.render import render_spec, render_tasks
from helpers import clarification_payload, ready_payload


class RenderTests(unittest.TestCase):
    def test_spec_contains_requirements_and_non_goals(self):
        result = PlanningResult.model_validate(ready_payload())
        text = render_spec(result.spec)
        self.assertIn("空输入返回 0", text)
        self.assertIn("不增加图形界面", text)

    def test_tasks_render_every_contract_field(self):
        result = PlanningResult.model_validate(ready_payload())
        text = render_tasks(result)
        for value in (
            "T01",
            "复现并定位空输入崩溃",
            "src/calculator.py",
            "depends_on",
            "stop_rules",
            "python -m unittest tests.test_calculator -v",
        ):
            self.assertIn(value, text)

    def test_clarification_renders_questions_instead_of_tasks(self):
        result = PlanningResult.model_validate(clarification_payload())
        text = render_tasks(result)
        self.assertIn("待澄清", text)
        self.assertIn("已发货订单是否允许直接退回待付款", text)
        self.assertNotIn("## T01", text)


if __name__ == "__main__":
    unittest.main()
