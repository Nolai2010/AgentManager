import json
import os
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tkinter import ttk

from .adapters import get_adapter
from .adapters.base import AgentAdapterConfig
from .merger import discard_patch, merge_run
from .planner import PlanningFailed, plan_requirement
from .probe import probe_provider
from .provider import ProviderClient, ProviderSettings, redact_secrets
from .render import render_spec, render_tasks
from .scheduler import schedule_tasks
from .secrets import SecretStoreError
from .settings import AppSettings, SettingsError, SettingsStore
from .skills import SkillCatalog
from .store import RunRecord, RunStore


class AgentManagerApp:
    def __init__(self, root: tk.Tk, store: RunStore | None = None, settings_store: SettingsStore | None = None):
        self.root = root
        self.store = store or RunStore()
        self.settings_store = settings_store or SettingsStore()
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="agentmanager-ui")
        self.record: RunRecord | None = None
        self.closed = False
        self.history_ids: list[str] = []
        self.busy = False
        self.base_url_var = tk.StringVar()
        self.model_var = tk.StringVar()
        self.api_key_var = tk.StringVar()
        self.remember_key_var = tk.BooleanVar(value=False)
        self.input_price_var = tk.StringVar(value="0")
        self.output_price_var = tk.StringVar(value="0")
        self.mode_var = tk.StringVar(value="尚未探测")
        self.evidence_var = tk.StringVar(value="保存配置后可探测模型的结构化输出能力。")
        self.status_var = tk.StringVar(value="就绪")
        self.manual_minutes_var = tk.StringVar()
        self.human_passed_var = tk.StringVar(value="未评审")
        self.adapter_var = tk.StringVar(value="fake")
        self.concurrency_var = tk.StringVar(value="4")
        self.validation_enabled_var = tk.BooleanVar(value=False)
        self.repo_path_var = tk.StringVar(value=str(Path.cwd()))
        self.execution_task_var = tk.StringVar()

        self.root.title("AgentManager 智能体协调器")
        self.root.geometry("1180x780")
        self.root.minsize(980, 650)
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(2, weight=1)
        self._configure_style()
        self._build_configuration()
        self._build_request()
        self._build_results()
        self._build_status()
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self._load_settings()
        self.refresh_history()

    def _configure_style(self):
        style = ttk.Style(self.root)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        style.configure(".", font=("Microsoft YaHei UI", 10))
        style.configure("Title.TLabel", font=("Microsoft YaHei UI", 16, "bold"))
        style.configure("Hint.TLabel", foreground="#555555")

    def _build_configuration(self):
        frame = ttk.LabelFrame(self.root, text="模型配置", padding=10)
        frame.grid(row=0, column=0, sticky="ew", padx=10, pady=(10, 6))
        frame.columnconfigure(1, weight=1)
        frame.columnconfigure(4, weight=1)
        ttk.Label(frame, text="Base URL").grid(row=0, column=0, sticky="w")
        ttk.Entry(frame, textvariable=self.base_url_var).grid(row=0, column=1, columnspan=3, sticky="ew", padx=(6, 14))
        ttk.Label(frame, text="模型名").grid(row=0, column=4, sticky="w")
        ttk.Entry(frame, textvariable=self.model_var).grid(row=0, column=5, sticky="ew", padx=6)
        ttk.Label(frame, text="API Key").grid(row=1, column=0, sticky="w", pady=(8, 0))
        self.api_key_entry = ttk.Entry(frame, textvariable=self.api_key_var, show="*")
        self.api_key_entry.grid(row=1, column=1, columnspan=3, sticky="ew", padx=(6, 14), pady=(8, 0))
        ttk.Checkbutton(frame, text="记住密钥（Windows DPAPI 加密）", variable=self.remember_key_var).grid(
            row=1, column=4, columnspan=2, sticky="w", pady=(8, 0)
        )
        ttk.Label(frame, text="输入价格 / 百万 token").grid(row=2, column=0, sticky="w", pady=(8, 0))
        ttk.Entry(frame, textvariable=self.input_price_var, width=12).grid(row=2, column=1, sticky="w", padx=6, pady=(8, 0))
        ttk.Label(frame, text="输出价格 / 百万 token").grid(row=2, column=3, sticky="w", pady=(8, 0))
        ttk.Entry(frame, textvariable=self.output_price_var, width=12).grid(row=2, column=4, sticky="w", padx=6, pady=(8, 0))
        self.save_button = ttk.Button(frame, text="保存配置", command=self.save_settings)
        self.save_button.grid(row=3, column=0, sticky="w", pady=(10, 0))
        self.probe_button = ttk.Button(frame, text="探测能力", command=self.start_probe)
        self.probe_button.grid(row=3, column=1, sticky="w", padx=(6, 0), pady=(10, 0))
        ttk.Label(frame, text="输出档位").grid(row=3, column=3, sticky="e", pady=(10, 0))
        ttk.Label(frame, textvariable=self.mode_var, style="Title.TLabel").grid(row=3, column=4, columnspan=2, sticky="w", pady=(10, 0))
        ttk.Label(frame, textvariable=self.evidence_var, style="Hint.TLabel", wraplength=720).grid(
            row=4, column=0, columnspan=6, sticky="w", pady=(8, 0)
        )

    def _build_request(self):
        frame = ttk.LabelFrame(self.root, text="软件需求", padding=10)
        frame.grid(row=1, column=0, sticky="ew", padx=10, pady=6)
        frame.columnconfigure(0, weight=1)
        self.request_text = tk.Text(frame, height=5, wrap="word", undo=True, font=("Microsoft YaHei UI", 10))
        self.request_text.grid(row=0, column=0, sticky="ew")
        self.generate_button = ttk.Button(frame, text="生成规格与任务契约", command=self.start_plan)
        self.generate_button.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        ttk.Label(frame, text="第一阶段只生成契约，不执行任务中的 validation 命令。", style="Hint.TLabel").grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(6, 0)
        )

    def _text_view(self, parent: ttk.Notebook, title: str) -> tk.Text:
        frame = ttk.Frame(parent, padding=6)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)
        text = tk.Text(frame, wrap="word", state="disabled", font=("Consolas", 10))
        text.grid(row=0, column=0, sticky="nsew")
        scrollbar = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        text.configure(yscrollcommand=scrollbar.set)
        parent.add(frame, text=title)
        return text

    def _build_results(self):
        pane = ttk.PanedWindow(self.root, orient="horizontal")
        pane.grid(row=2, column=0, sticky="nsew", padx=10, pady=6)
        left = ttk.Frame(pane, padding=(0, 0, 8, 0))
        left.columnconfigure(0, weight=1)
        left.rowconfigure(0, weight=1)
        self.views = ttk.Notebook(left)
        self.views.grid(row=0, column=0, sticky="nsew")
        self.spec_text = self._text_view(self.views, "规格")
        self.tasks_text = self._text_view(self.views, "任务契约")
        self.validation_text = self._text_view(self.views, "校验结果")
        self.raw_text = self._text_view(self.views, "原始返回")
        self.metadata_text = self._text_view(self.views, "运行元数据")
        self._build_execution_views()
        pane.add(left, weight=3)

        right = ttk.LabelFrame(pane, text="本地运行历史", padding=8)
        right.columnconfigure(0, weight=1)
        right.rowconfigure(1, weight=1)
        self.history_list = tk.Listbox(right, width=40, exportselection=False)
        self.history_list.grid(row=1, column=0, sticky="nsew")
        history_scroll = ttk.Scrollbar(right, orient="vertical", command=self.history_list.yview)
        history_scroll.grid(row=1, column=1, sticky="ns")
        self.history_list.configure(yscrollcommand=history_scroll.set)
        buttons = ttk.Frame(right)
        buttons.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        ttk.Button(buttons, text="刷新", command=self.refresh_history).grid(row=0, column=0)
        ttk.Button(buttons, text="打开", command=self.open_selected).grid(row=0, column=1, padx=(6, 0))
        ttk.Button(buttons, text="重新校验", command=self.validate_selected).grid(row=0, column=2, padx=(6, 0))
        ttk.Button(buttons, text="输出目录", command=self.open_output_directory).grid(row=0, column=3, padx=(6, 0))
        ttk.Label(right, text="人工修改分钟数").grid(row=3, column=0, sticky="w", pady=(12, 0))
        ttk.Entry(right, textvariable=self.manual_minutes_var, width=12).grid(row=3, column=1, sticky="e", pady=(12, 0))
        ttk.Label(right, text="人工结论").grid(row=4, column=0, sticky="w", pady=(6, 0))
        ttk.Combobox(right, textvariable=self.human_passed_var, values=["未评审", "通过", "未通过"], state="readonly").grid(
            row=4, column=1, sticky="e", pady=(6, 0)
        )
        ttk.Button(right, text="保存评审", command=self.save_review).grid(row=5, column=0, columnspan=2, sticky="ew", pady=(10, 0))
        pane.add(right, weight=1)

    def _build_execution_views(self):
        execution = ttk.Frame(self.views, padding=6)
        execution.columnconfigure(0, weight=1)
        execution.rowconfigure(3, weight=1)
        controls = ttk.Frame(execution)
        controls.grid(row=0, column=0, sticky="ew")
        ttk.Label(controls, text="适配器").grid(row=0, column=0, sticky="w")
        ttk.Combobox(controls, textvariable=self.adapter_var, values=["fake", "claude", "codex", "qoder"], state="readonly", width=10).grid(
            row=0, column=1, padx=(4, 12)
        )
        ttk.Label(controls, text="并发").grid(row=0, column=2, sticky="w")
        ttk.Spinbox(controls, from_=1, to=8, textvariable=self.concurrency_var, width=4).grid(row=0, column=3, padx=(4, 12))
        ttk.Checkbutton(controls, text="应用后执行 validation", variable=self.validation_enabled_var).grid(row=0, column=4, sticky="w")
        self.execute_button = ttk.Button(controls, text="执行任务", command=self.start_execution)
        self.execute_button.grid(row=0, column=5, padx=12)
        ttk.Label(execution, text="主仓库").grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(execution, textvariable=self.repo_path_var).grid(row=2, column=0, sticky="ew", pady=(2, 6))
        self.execution_text = tk.Text(execution, wrap="word", state="disabled", font=("Consolas", 10))
        self.execution_text.configure(state="normal")
        self.execution_text.insert("1.0", "尚未执行。\n")
        self.execution_text.configure(state="disabled")
        self.execution_text.grid(row=3, column=0, sticky="nsew")
        self.views.add(execution, text="执行")

        review = ttk.Frame(self.views, padding=6)
        review.columnconfigure(0, weight=1)
        review.rowconfigure(2, weight=1)
        actions = ttk.Frame(review)
        actions.grid(row=0, column=0, sticky="ew")
        ttk.Label(actions, text="任务").grid(row=0, column=0, sticky="w")
        self.patch_task_combo = ttk.Combobox(actions, textvariable=self.execution_task_var, state="readonly", width=12)
        self.patch_task_combo.grid(row=0, column=1, padx=(4, 12))
        self.patch_task_combo.bind("<<ComboboxSelected>>", lambda _event: self.show_selected_patch())
        self.apply_patch_button = ttk.Button(actions, text="应用补丁", command=lambda: self.start_merge(selected=True))
        self.apply_patch_button.grid(row=0, column=2, padx=4)
        self.discard_patch_button = ttk.Button(actions, text="丢弃补丁", command=self.discard_selected_patch)
        self.discard_patch_button.grid(row=0, column=3, padx=4)
        self.merge_button = ttk.Button(actions, text="合并全部", command=lambda: self.start_merge(selected=False))
        self.merge_button.grid(row=0, column=4, padx=4)
        self.patch_text = tk.Text(review, wrap="none", state="disabled", font=("Consolas", 10))
        self.patch_text.grid(row=2, column=0, sticky="nsew")
        self.views.add(review, text="Patch 审查")
        self.merge_text = self._text_view(self.views, "合并报告")

    def _build_status(self):
        ttk.Label(self.root, textvariable=self.status_var, relief="sunken", anchor="w", padding=(8, 4)).grid(
            row=3, column=0, sticky="ew", padx=10, pady=(0, 10)
        )

    def _load_settings(self):
        try:
            settings, key = self.settings_store.load()
        except (SettingsError, SecretStoreError, OSError) as error:
            self.status_var.set(f"设置读取失败：{error}")
            return
        self.base_url_var.set(settings.base_url)
        self.model_var.set(settings.model)
        self.api_key_var.set(key or "")
        self.remember_key_var.set(settings.remember_key)
        self.input_price_var.set(str(settings.input_price_per_million))
        self.output_price_var.set(str(settings.output_price_per_million))

    def collect_settings(self) -> ProviderSettings:
        return ProviderSettings(
            base_url=self.base_url_var.get(),
            api_key=self.api_key_var.get(),
            model=self.model_var.get(),
            input_price_per_million=float(self.input_price_var.get() or 0),
            output_price_per_million=float(self.output_price_var.get() or 0),
            remember_key=self.remember_key_var.get(),
        )

    def save_settings(self):
        try:
            settings = self.collect_settings()
            saved = AppSettings(
                base_url=settings.base_url,
                model=settings.model,
                input_price_per_million=settings.input_price_per_million,
                output_price_per_million=settings.output_price_per_million,
                remember_key=settings.remember_key,
            )
            self.settings_store.save(saved, settings.api_key.get_secret_value())
        except (ValueError, SettingsError, SecretStoreError, OSError) as error:
            self.status_var.set(f"配置保存失败：{redact_secrets(str(error), [self.api_key_var.get()])}")
            return
        self.status_var.set("配置已保存；未勾选记住密钥时不会写入密钥文件。")

    def _set_busy(self, busy: bool):
        self.busy = busy
        state = "disabled" if busy else "normal"
        self.generate_button.configure(state=state)
        self.probe_button.configure(state=state)
        self.execute_button.configure(state=state)
        self.apply_patch_button.configure(state=state)
        self.discard_patch_button.configure(state=state)
        self.merge_button.configure(state=state)

    def start_probe(self):
        if self.busy:
            return
        try:
            settings = self.collect_settings()
        except ValueError as error:
            self.status_var.set(f"配置无效：{error}")
            return
        self._set_busy(True)
        self.status_var.set("正在探测结构化输出能力……")

        def operation():
            with ProviderClient(settings) as client:
                return probe_provider(client)

        def success(result):
            self.mode_var.set(result.mode)
            self.evidence_var.set(result.evidence)
            self.status_var.set("能力探测完成")

        def failure(error):
            self.status_var.set(redact_secrets(f"能力探测失败：{error}", [settings.api_key.get_secret_value()]))

        self._submit(operation, success, failure)

    def start_plan(self):
        if self.busy:
            return
        request = self.request_text.get("1.0", "end").strip()
        if not request:
            self.status_var.set("请先输入软件需求。")
            return
        try:
            settings = self.collect_settings()
        except ValueError as error:
            self.status_var.set(f"配置无效：{error}")
            return
        self._set_busy(True)
        self.status_var.set("正在生成规格与任务契约……")

        def operation():
            return plan_requirement(request, settings, self.store, SkillCatalog())

        def success(record):
            self.show_record(record)
            self.refresh_history(record.run_id)
            self.status_var.set(f"规划完成：{record.run_id}")

        def failure(error):
            if isinstance(error, PlanningFailed):
                self.show_record(error.record)
                self.refresh_history(error.record.run_id)
            self.status_var.set(redact_secrets(f"规划失败：{error}", [settings.api_key.get_secret_value()]))

        self._submit(operation, success, failure)

    def _submit(self, operation, success, failure):
        future = self.executor.submit(operation)

        def completed(done):
            try:
                result = done.result()
            except Exception as error:
                self.root.after(0, lambda: self._finish_failure(error, failure))
            else:
                self.root.after(0, lambda: self._finish_success(result, success))

        future.add_done_callback(completed)

    def _finish_success(self, result, callback):
        self._set_busy(False)
        callback(result)

    def _finish_failure(self, error, callback):
        self._set_busy(False)
        callback(error)

    @staticmethod
    def _write_text(widget: tk.Text, content: str):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", content)
        widget.configure(state="disabled")

    def show_record(self, record: RunRecord):
        self.record = record
        if record.result:
            specification = render_spec(record.result.spec)
            tasks = render_tasks(record.result)
            validation = record.validation.model_dump_json(indent=2) if record.validation else "尚未校验"
        else:
            specification = "# 规格\n\n尚未生成。\n"
            tasks = "# 任务契约\n\n尚未生成。\n"
            validation = record.validation.model_dump_json(indent=2) if record.validation else "尚未校验"
        metadata = record.model_dump(
            exclude={"result", "validation", "raw_responses"},
            mode="json",
        )
        self._write_text(self.spec_text, specification)
        self._write_text(self.tasks_text, tasks)
        self._write_text(self.validation_text, validation)
        self._write_text(self.raw_text, json.dumps(record.raw_responses, ensure_ascii=False, indent=2))
        self._write_text(self.metadata_text, json.dumps(metadata, ensure_ascii=False, indent=2))
        self.manual_minutes_var.set("" if record.manual_minutes is None else str(record.manual_minutes))
        self.human_passed_var.set(
            "未评审" if record.human_passed is None else ("通过" if record.human_passed else "未通过")
        )
        try:
            self.show_execution(self.store.load_execution(record.run_id))
            self.show_merge_report(self.store.load_merge_report(record.run_id))
        except (OSError, ValueError):
            self.show_execution(None)
            self.show_merge_report(None)

    def refresh_history(self, selected_id: str | None = None):
        try:
            records = self.store.list_runs()
        except (OSError, ValueError) as error:
            self.status_var.set(f"历史读取失败：{error}")
            return
        self.history_ids = [record.run_id for record in records]
        self.history_list.delete(0, "end")
        for index, record in enumerate(records):
            status = record.result.status if record.result else "失败"
            self.history_list.insert("end", f"{record.created_at[:19]}  {status}  {record.model}")
            if record.run_id == selected_id:
                self.history_list.selection_set(index)
                self.history_list.see(index)

    def _selected_id(self) -> str | None:
        selection = self.history_list.curselection()
        return self.history_ids[selection[0]] if selection else None

    def open_selected(self):
        run_id = self._selected_id()
        if not run_id:
            self.status_var.set("请先在历史列表中选择一条运行记录。")
            return
        try:
            self.show_record(self.store.load_run(run_id))
        except (OSError, ValueError) as error:
            self.status_var.set(f"运行记录读取失败：{error}")
            return
        self.status_var.set(f"已打开：{run_id}")

    def validate_selected(self):
        run_id = self._selected_id()
        if not run_id:
            self.status_var.set("请先选择运行记录。")
            return
        try:
            report = self.store.validate_edit(run_id)
            self.show_record(self.store.load_run(run_id))
        except (OSError, ValueError) as error:
            self.status_var.set(f"重新校验失败：{error}")
            return
        self.status_var.set("人工编辑后的 result.json 校验通过。" if report.valid else "人工编辑后的 result.json 校验失败。")

    def open_output_directory(self):
        if self.record is None:
            self.status_var.set("当前没有可打开的运行记录。")
            return
        directory = self.store.root / self.record.run_id
        try:
            if os.name == "nt":
                os.startfile(directory)
            else:
                self.status_var.set(f"输出目录：{directory}")
        except OSError as error:
            self.status_var.set(f"无法打开输出目录：{error}")

    def save_review(self):
        if self.record is None:
            self.status_var.set("请先打开一条运行记录。")
            return
        try:
            minutes = float(self.manual_minutes_var.get())
            if minutes < 0:
                raise ValueError("分钟数不能为负")
        except ValueError as error:
            self.status_var.set(f"评审数据无效：{error}")
            return
        choice = self.human_passed_var.get()
        if choice not in {"通过", "未通过"}:
            self.status_var.set("请选择人工结论。")
            return
        record = self.store.load_run(self.record.run_id)
        record.manual_minutes = minutes
        record.human_passed = choice == "通过"
        try:
            self.store.save(record)
        except OSError as error:
            self.status_var.set(f"评审保存失败：{error}")
            return
        self.show_record(record)
        self.status_var.set("人工评审已保存。")

    def start_execution(self):
        if self.busy or self.record is None or self.record.result is None or not self.record.result.tasks:
            self.status_var.set("请先打开一条包含任务契约的运行记录。")
            return
        try:
            concurrency = int(self.concurrency_var.get())
            repo_path = Path(self.repo_path_var.get()).resolve()
            settings = self.collect_settings()
        except (ValueError, OSError) as error:
            self.status_var.set(f"执行配置无效：{error}")
            return
        adapter_name = self.adapter_var.get()
        secrets = [settings.api_key.get_secret_value()]
        if adapter_name == "fake":
            adapter = get_adapter("fake")
        else:
            environment = {}
            if adapter_name == "claude":
                environment = {"ANTHROPIC_API_KEY": secrets[0], "ANTHROPIC_BASE_URL": settings.base_url}
            elif adapter_name == "codex":
                environment = {"OPENAI_API_KEY": secrets[0], "OPENAI_BASE_URL": settings.base_url}
            adapter = get_adapter(adapter_name, AgentAdapterConfig(env=environment))
        record = self.record
        run_dir = self.store.root / record.run_id
        self._set_busy(True)
        self.status_var.set("正在执行任务契约……")
        self._write_text(self.execution_text, "")

        def operation():
            def on_event(event):
                self.root.after(0, lambda: self._append_execution_event(event))

            return schedule_tasks(
                record.result.tasks,
                repo_path,
                run_dir,
                adapter,
                concurrency=concurrency,
                secrets=secrets,
                on_event=on_event,
                model_id=settings.model or "unknown",
                provider_mode=self.mode_var.get() if self.mode_var.get() in {"STRICT_SCHEMA", "JSON_SCHEMA", "VALIDATOR_RETRY"} else None,
                task_type="other",
            )

        def success(execution):
            self.show_execution(execution)
            self.status_var.set(f"执行完成：{execution.status}")

        def failure(error):
            self.status_var.set(redact_secrets(f"执行失败：{error}", secrets))

        self._submit(operation, success, failure)

    def _append_execution_event(self, event):
        if self.closed:
            return
        self.execution_text.configure(state="normal")
        self.execution_text.insert("end", f"{event.get('task_id', '')} {event.get('status', '')} {event.get('message', '')}\n")
        self.execution_text.see("end")
        self.execution_text.configure(state="disabled")

    def show_execution(self, execution):
        if execution is None:
            self._write_text(self.execution_text, "尚未执行。\n")
            self.patch_task_combo.configure(values=[])
            return
        lines = [f"adapter={execution.adapter} concurrency={execution.concurrency} status={execution.status}"]
        for task in execution.tasks:
            lines.append(
                f"{task.task_id} [{task.status}] validation={task.validation_status} "
                f"scope_drift={task.scope_drift} structural_drift={task.structural_drift} "
                f"intent_review_required={task.intent_review_required} {task.error_kind or ''} {task.queue_reason}".rstrip()
            )
            if task.error:
                lines.append(f"  error: {task.error}")
            if task.patch_path:
                lines.append(f"  patch: {task.patch_path}")
            for stream in ("stdout", "stderr"):
                try:
                    content = self.store.read_log(execution.run_id, task.task_id, stream)
                except OSError:
                    continue
                if content:
                    lines.append(f"  {stream} tail: {content[-2000:]}")
        self._write_text(self.execution_text, "\n".join(lines) + "\n")
        self.patch_task_combo.configure(values=[task.task_id for task in execution.tasks if task.patch_path])
        if execution.tasks and not self.execution_task_var.get():
            self.execution_task_var.set(next((task.task_id for task in execution.tasks if task.patch_path), ""))

    def show_selected_patch(self):
        task_id = self.execution_task_var.get()
        if not task_id or self.record is None:
            return
        try:
            patch = self.store.read_patch(self.record.run_id, task_id).decode("utf-8", errors="replace")
        except OSError as error:
            self.status_var.set(f"patch 读取失败：{error}")
            return
        self._write_text(self.patch_text, patch)

    def discard_selected_patch(self):
        task_id = self.execution_task_var.get()
        if not task_id or self.record is None:
            self.status_var.set("请先选择要丢弃的补丁。")
            return
        try:
            execution = discard_patch(self.store.root / self.record.run_id, task_id)
        except (OSError, ValueError) as error:
            self.status_var.set(f"补丁丢弃失败：{error}")
            return
        self.show_execution(execution)
        self.status_var.set(f"已丢弃：{task_id}")

    def start_merge(self, selected: bool):
        if self.busy or self.record is None or self.record.result is None:
            self.status_var.set("请先打开一条运行记录。")
            return
        record = self.record
        run_dir = self.store.root / record.run_id
        repo_path = Path(self.repo_path_var.get()).resolve()
        task_id = self.execution_task_var.get()
        self._set_busy(True)
        self.status_var.set("正在应用补丁……")

        def operation():
            execution = self.store.load_execution(record.run_id)
            if execution is None:
                raise ValueError("尚未执行任务")
            return merge_run(
                repo_path,
                run_dir,
                record.result.tasks,
                execution,
                validation_enabled=self.validation_enabled_var.get(),
                selected_task_ids=[task_id] if selected else None,
            )

        def success(report):
            self.show_merge_report(report)
            self.show_execution(self.store.load_execution(record.run_id))
            self.status_var.set(f"合并结果：{report.status}")

        def failure(error):
            self.status_var.set(f"合并失败：{error}")

        self._submit(operation, success, failure)

    def show_merge_report(self, report):
        if report is None:
            self._write_text(self.merge_text, "尚未合并。\n")
            return
        self._write_text(self.merge_text, report.model_dump_json(indent=2) + "\n")

    def close(self):
        if self.closed:
            return
        self.closed = True
        self.executor.shutdown(wait=False, cancel_futures=True)
        if self.root.winfo_exists():
            self.root.destroy()


def launch() -> int:
    root = tk.Tk()
    app = AgentManagerApp(root)
    try:
        root.mainloop()
    finally:
        app.close()
    return 0
