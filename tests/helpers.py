def make_task(task_id="T01", depends_on=None):
    return {
        "id": task_id,
        "goal": "修复空输入导致计算崩溃的问题",
        "requirement_ids": ["R01"],
        "acceptance_criteria": [
            "空输入返回 0 且不抛出异常",
            "现有非空输入结果保持不变",
            "新增测试覆盖空输入分支",
        ],
        "write_scope": ["src/calculator.py", "tests/test_calculator.py"],
        "depends_on": depends_on or [],
        "stop_rules": ["不得修改无关模块", "现有测试失败时停止"],
        "validation": [
            {
                "command": "python -m unittest tests.test_calculator -v",
                "cwd": ".",
                "expected_exit_code": 0,
            }
        ],
    }


def ready_payload():
    payload = {
        "schema_version": "1.0",
        "status": "ready",
        "spec": {
            "title": "修复计算器空输入",
            "summary": "让计算器在空输入时返回确定结果，并保持现有行为。",
            "requirements": [
                {"id": "R01", "statement": "空输入返回 0", "priority": "must"},
                {"id": "R02", "statement": "保持非空输入行为", "priority": "must"},
                {"id": "R03", "statement": "补充回归测试", "priority": "should"},
            ],
            "non_goals": ["不增加图形界面"],
            "assumptions": ["输入为可选整数"],
        },
        "questions": [],
        "tasks": [
            make_task("T01"),
            make_task("T02", ["T01"]),
            make_task("T03", ["T02"]),
        ],
    }
    payload["tasks"][0]["goal"] = "复现并定位空输入崩溃"
    payload["tasks"][0]["requirement_ids"] = ["R01"]
    payload["tasks"][1]["goal"] = "修复空输入处理逻辑"
    payload["tasks"][1]["requirement_ids"] = ["R02"]
    payload["tasks"][2]["goal"] = "补充空输入回归测试"
    payload["tasks"][2]["requirement_ids"] = ["R03"]
    return payload


def clarification_payload():
    return {
        "schema_version": "1.0",
        "status": "needs_clarification",
        "spec": {
            "title": "订单状态流转",
            "summary": "需求描述了多个状态，但没有说明允许的流转方向。",
            "requirements": [
                {"id": "R01", "statement": "支持订单状态流转", "priority": "must"}
            ],
            "non_goals": ["不设计后台界面"],
            "assumptions": [],
        },
        "questions": [
            {
                "id": "Q01",
                "kind": "state_transition",
                "question": "已发货订单是否允许直接退回待付款？",
                "blocks": ["R01"],
            }
        ],
        "tasks": [],
    }
