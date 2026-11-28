import json
import os
import tempfile
import tkinter as tk
import unittest
from pathlib import Path

from agentmanager.secrets import SecretStore
from agentmanager.settings import SettingsStore
from agentmanager.store import RunStore
from agentmanager.ui import AgentManagerApp
from agentmanager.validator import validate_planning_payload
from fake_provider import FakeProvider
from helpers import clarification_payload, ready_payload


@unittest.skipUnless(os.name == "nt", "Tkinter 桌面测试仅在 Windows 运行")
class UiTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root_path = Path(self.temporary.name)
        self.store = RunStore(self.root_path / "runs")
        self.settings_store = SettingsStore(
            path=self.root_path / "settings.json",
            secret_store=SecretStore(self.root_path / "secret.dat"),
        )
        self.root = tk.Tk()
        self.root.withdraw()
        self.app = AgentManagerApp(self.root, store=self.store, settings_store=self.settings_store)
        self.root.update_idletasks()

    def tearDown(self):
        self.app.close()
        self.temporary.cleanup()

    def make_record(self, payload=None):
        record = self.store.create("修复空输入", "http://127.0.0.1:1/v1", "test-model")
        report, result = validate_planning_payload(payload or ready_payload())
        record.result = result
        record.validation = report
        record.raw_responses = [json.dumps(payload or ready_payload(), ensure_ascii=False)]
        self.store.save(record)
        return record

    def test_window_exposes_configuration_and_result_views(self):
        self.assertEqual(self.app.base_url_var.get(), "")
        self.assertEqual(self.app.api_key_entry.cget("show"), "*")
        self.assertEqual(
            {self.app.views.tab(index, "text") for index in range(len(self.app.views.tabs()))},
            {"规格", "任务契约", "校验结果", "原始返回", "运行元数据", "执行", "Patch 审查", "合并报告"},
        )

    def test_execution_controls_expose_safe_defaults(self):
        self.assertEqual(self.app.adapter_var.get(), "fake")
        self.assertEqual(self.app.concurrency_var.get(), "4")
        self.assertFalse(self.app.validation_enabled_var.get())
        self.assertIn("执行", self.app.execution_text.get("1.0", "end"))

    def test_collect_settings_uses_entered_values(self):
        self.app.base_url_var.set("http://127.0.0.1:1234/v1")
        self.app.model_var.set("test-model")
        self.app.api_key_var.set("sk-ui-secret")
        settings = self.app.collect_settings()
        self.assertEqual(settings.base_url, "http://127.0.0.1:1234/v1")
        self.assertEqual(settings.model, "test-model")
        self.assertEqual(settings.api_key.get_secret_value(), "sk-ui-secret")

    def test_ready_result_populates_all_views(self):
        record = self.make_record()
        self.app.show_record(record)
        self.assertIn("修复计算器空输入", self.app.spec_text.get("1.0", "end"))
        self.assertIn("复现并定位空输入崩溃", self.app.tasks_text.get("1.0", "end"))
        self.assertIn('"valid": true', self.app.validation_text.get("1.0", "end"))
        self.assertIn("schema_version", self.app.raw_text.get("1.0", "end"))
        self.assertIn("test-model", self.app.metadata_text.get("1.0", "end"))

    def test_clarification_result_shows_questions_without_tasks(self):
        record = self.make_record(clarification_payload())
        self.app.show_record(record)
        tasks = self.app.tasks_text.get("1.0", "end")
        self.assertIn("已发货订单", tasks)
        self.assertNotIn("T01", tasks)

    def test_save_settings_encrypts_key_and_omits_it_from_json(self):
        self.app.base_url_var.set("http://127.0.0.1:1234/v1")
        self.app.model_var.set("test-model")
        self.app.api_key_var.set("sk-ui-secret")
        self.app.remember_key_var.set(True)
        self.app.save_settings()
        self.assertNotIn("sk-ui-secret", self.settings_store.path.read_text(encoding="utf-8"))
        settings, key = self.settings_store.load()
        self.assertTrue(settings.remember_key)
        self.assertEqual(key, "sk-ui-secret")

    def test_human_review_is_saved_to_run(self):
        record = self.make_record()
        self.app.show_record(record)
        self.app.manual_minutes_var.set("2.5")
        self.app.human_passed_var.set("通过")
        self.app.save_review()
        updated = self.store.load_run(record.run_id)
        self.assertEqual(updated.manual_minutes, 2.5)
        self.assertTrue(updated.human_passed)
    def wait_for_idle(self):
        def check():
            if not self.app.busy:
                self.root.quit()
            else:
                self.root.after(10, check)

        self.root.after(10, check)
        self.root.after(15000, self.root.quit)
        self.root.mainloop()

    def test_probe_button_uses_real_http_and_displays_mode(self):
        self.app.base_url_var.set("http://127.0.0.1:1/v1")
        self.app.model_var.set("test-model")
        self.app.api_key_var.set("sk-ui-secret")
        probe = {
            "choices": [{"message": {"content": '{"status":"ok"}'}}],
            "usage": {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3},
        }
        with FakeProvider([(200, probe)]) as server:
            self.app.base_url_var.set(server.base_url)
            self.app.start_probe()
            self.wait_for_idle()
        self.assertFalse(self.app.busy)
        self.assertEqual(self.app.mode_var.get(), "STRICT_SCHEMA")
        self.assertIn("探测完成", self.app.status_var.get())

    def test_generate_button_completes_full_planning_flow(self):
        self.app.model_var.set("test-model")
        self.app.api_key_var.set("sk-ui-secret")
        self.app.request_text.insert("1.0", "修复空输入导致计算崩溃的问题")
        probe = {
            "choices": [{"message": {"content": '{"status":"ok"}'}}],
            "usage": {"prompt_tokens": 2, "completion_tokens": 1, "total_tokens": 3},
        }
        planning = {
            "choices": [{"message": {"content": json.dumps(ready_payload(), ensure_ascii=False)}}],
            "usage": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30},
        }
        with FakeProvider([(200, probe), (200, planning)]) as server:
            self.app.base_url_var.set(server.base_url)
            self.app.start_plan()
            self.wait_for_idle()
        self.assertFalse(self.app.busy)
        self.assertIsNotNone(self.app.record)
        self.assertTrue(self.app.record.validation.valid)
        self.assertIn("规划完成", self.app.status_var.get())
        self.assertEqual(len(self.app.history_ids), 1)


if __name__ == "__main__":
    unittest.main()
