import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from .adapters import get_adapter
from .adapters.base import AgentAdapterConfig
from .merger import merge_run
from .models import PlanningResult
from .planner import PlanningFailed, plan_requirement
from .eval import compare_many_runs, compare_runs, run_eval
from .export import export_tasks
from .provider import ProviderSettings, redact_secrets
from .schema import check_schema, write_schema
from .secrets import SecretStoreError
from .settings import SettingsError, SettingsStore
from .scheduler import schedule_tasks
from .store import RunStore


def launch_ui() -> int:
    from .ui import launch

    return launch()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="AgentManager", description="把软件需求转成可验收的规格与任务契约")
    commands = parser.add_subparsers(dest="command")

    schema = commands.add_parser("schema", help="检查或生成输出契约 schema")
    schema_commands = schema.add_subparsers(dest="schema_command", required=True)
    schema_commands.add_parser("check", help="检查 schema 是否与代码一致")
    schema_commands.add_parser("write", help="从 Pydantic 模型重新生成 schema")

    plan = commands.add_parser("plan", help="规划一条需求并保存本地 run")
    request = plan.add_mutually_exclusive_group()
    request.add_argument("--request", help="直接提供需求文本")
    request.add_argument("--request-file", type=Path, help="从 UTF-8 文件读取需求")
    plan.add_argument("--base-url", help="覆盖已保存的 Base URL")
    plan.add_argument("--model", help="覆盖已保存的模型名")
    plan.add_argument("--api-key-env", default="AGENTMANAGER_API_KEY", help="读取 API Key 的环境变量名")
    plan.add_argument("--input-price", type=float, help="每百万输入 token 价格")
    plan.add_argument("--output-price", type=float, help="每百万输出 token 价格")
    plan.add_argument("--settings-file", type=Path, help="本机设置文件路径")
    plan.add_argument("--runs-dir", type=Path, default=Path("runs"), help="run 输出目录")

    evaluation = commands.add_parser("eval", help="运行可复跑的规划 eval 集")
    eval_commands = evaluation.add_subparsers(dest="eval_command", required=True)
    eval_run = eval_commands.add_parser("run", help="运行用例集并写入 CSV 与 summary.json")
    eval_run.add_argument("--suite", type=Path, required=True, help="eval 用例集 JSON")
    eval_run.add_argument("--out", type=Path, required=True, help="结果输出目录")
    eval_run.add_argument("--base-url", help="覆盖已保存的 Base URL")
    eval_run.add_argument("--model", help="覆盖已保存的模型名")
    eval_run.add_argument("--api-key-env", default="AGENTMANAGER_API_KEY", help="读取 API Key 的环境变量名")
    eval_run.add_argument("--input-price", type=float, help="每百万输入 token 价格")
    eval_run.add_argument("--output-price", type=float, help="每百万输出 token 价格")
    eval_run.add_argument("--settings-file", type=Path, help="本机设置文件路径")
    eval_compare = eval_commands.add_parser("compare", help="并排比较同一需求的两个 run")
    eval_compare.add_argument("--run", action="append", required=True)
    eval_compare.add_argument("--runs-dir", type=Path, default=Path("runs"))

    export = commands.add_parser("export", help="导出可直接交给 Agent CLI 的任务契约")
    export.add_argument("--run", required=True, dest="run_id")
    export.add_argument("--task", dest="task_id")
    export.add_argument("--out", type=Path, required=True)
    export.add_argument("--runs-dir", type=Path, default=Path("runs"))

    execution = commands.add_parser("run", help="在独立 worktree 中执行任务契约")
    execution.add_argument("--spec", type=Path, required=True, help="spec.json 路径")
    execution.add_argument("--repo", type=Path, required=True, help="主仓库路径")
    execution.add_argument("--adapter", choices=["fake", "claude", "codex", "qoder"], default="fake")
    execution.add_argument("--concurrency", type=int, default=4)
    execution.add_argument("--timeout", type=int, default=900)
    execution.add_argument("--model-id", default="unknown")
    execution.add_argument("--model-version", default="unknown")
    execution.add_argument("--provider-mode", choices=["STRICT_SCHEMA", "JSON_SCHEMA", "VALIDATOR_RETRY"])
    execution.add_argument("--task-type", default="other")
    execution.add_argument("--api-key-env", default="AGENTMANAGER_API_KEY")
    execution.add_argument("--settings-file", type=Path)
    execution.add_argument("--runs-dir", type=Path, default=Path("runs"))

    worktree = commands.add_parser("worktree", help="查看或清理任务 worktree")
    worktree_commands = worktree.add_subparsers(dest="worktree_command", required=True)
    worktree_list = worktree_commands.add_parser("list", help="列出当前 worktree")
    worktree_list.add_argument("--repo", type=Path, required=True)
    worktree_clean = worktree_commands.add_parser("clean", help="清理 AgentManager 创建的 worktree")
    worktree_clean.add_argument("--all", action="store_true", required=True)
    worktree_clean.add_argument("--repo", type=Path, required=True)

    merge = commands.add_parser("merge", help="人工触发 patch 合并")
    merge.add_argument("--run", required=True, dest="run_id")
    merge.add_argument("--repo", type=Path, required=True)
    merge.add_argument("--runs-dir", type=Path, default=Path("runs"))
    merge.add_argument("--run-validation", action="store_true")

    patch = commands.add_parser("patch", help="查看已捕获的 patch")
    patch_commands = patch.add_subparsers(dest="patch_command", required=True)
    patch_show = patch_commands.add_parser("show", help="显示指定任务的 patch")
    patch_show.add_argument("--run", required=True, dest="run_id")
    patch_show.add_argument("--task", required=True, dest="task_id")
    patch_show.add_argument("--runs-dir", type=Path, default=Path("runs"))

    runs = commands.add_parser("runs", help="查看或重新校验本地 run")
    run_commands = runs.add_subparsers(dest="runs_command", required=True)
    listing = run_commands.add_parser("list", help="列出 run")
    listing.add_argument("--runs-dir", type=Path, default=Path("runs"))
    showing = run_commands.add_parser("show", help="显示 run 元数据")
    showing.add_argument("run_id")
    showing.add_argument("--runs-dir", type=Path, default=Path("runs"))
    validating = run_commands.add_parser("validate", help="重新校验人工编辑后的 result.json")
    validating.add_argument("run_id")
    validating.add_argument("--runs-dir", type=Path, default=Path("runs"))
    return parser


def _plan(arguments: argparse.Namespace) -> int:
    if arguments.request is None and arguments.request_file is None:
        print("必须提供 --request 或 --request-file", file=sys.stderr)
        return 2
    if arguments.request is not None and not arguments.request.strip():
        print("需求不能为空", file=sys.stderr)
        return 2

    try:
        settings_store = SettingsStore(path=arguments.settings_file)
        saved, saved_key = settings_store.load()
    except (SettingsError, SecretStoreError, OSError) as error:
        print(f"设置读取失败：{error}", file=sys.stderr)
        return 2

    api_key = os.environ.get(arguments.api_key_env, "") or saved_key or ""
    if not api_key:
        print(f"缺少 API Key：请设置环境变量 {arguments.api_key_env}，或先在桌面界面保存", file=sys.stderr)
        return 2

    base_url = arguments.base_url if arguments.base_url is not None else saved.base_url
    model = arguments.model if arguments.model is not None else saved.model
    input_price = arguments.input_price if arguments.input_price is not None else saved.input_price_per_million
    output_price = arguments.output_price if arguments.output_price is not None else saved.output_price_per_million
    try:
        provider_settings = ProviderSettings(
            base_url=base_url,
            api_key=api_key,
            model=model,
            input_price_per_million=input_price,
            output_price_per_million=output_price,
        )
        if arguments.request_file is not None:
            request = arguments.request_file.read_text(encoding="utf-8")
        else:
            request = arguments.request
        if not request.strip():
            raise ValueError("需求不能为空")
    except (OSError, ValueError) as error:
        print(redact_secrets(f"输入或模型配置无效：{error}", [api_key]), file=sys.stderr)
        return 2

    try:
        record = plan_requirement(request, provider_settings, RunStore(arguments.runs_dir))
    except PlanningFailed as error:
        print(redact_secrets(str(error), [api_key]), file=sys.stderr)
        print(f"run_id={error.record.run_id}", file=sys.stderr)
        return 1

    print(f"run_id={record.run_id}")
    print(f"mode={record.mode}")
    print(f"status={record.result.status}")
    print(f"attempts={record.attempts}")
    print(f"directory={arguments.runs_dir / record.run_id}")
    return 0


def _eval(arguments: argparse.Namespace) -> int:
    try:
        settings_store = SettingsStore(path=arguments.settings_file)
        saved, saved_key = settings_store.load()
    except (SettingsError, SecretStoreError, OSError) as error:
        print(f"设置读取失败：{error}", file=sys.stderr)
        return 2

    api_key = os.environ.get(arguments.api_key_env, "") or saved_key or ""
    if not api_key:
        print(f"缺少 API Key：请设置环境变量 {arguments.api_key_env}，或先在桌面界面保存", file=sys.stderr)
        return 2
    try:
        settings = ProviderSettings(
            base_url=arguments.base_url if arguments.base_url is not None else saved.base_url,
            api_key=api_key,
            model=arguments.model if arguments.model is not None else saved.model,
            input_price_per_million=(
                arguments.input_price if arguments.input_price is not None else saved.input_price_per_million
            ),
            output_price_per_million=(
                arguments.output_price if arguments.output_price is not None else saved.output_price_per_million
            ),
        )
        summary = run_eval(arguments.suite, arguments.out, settings)
    except (ValueError, OSError) as error:
        print(redact_secrets(f"eval 无法运行：{error}", [api_key]), file=sys.stderr)
        return 2
    except RuntimeError as error:
        print(redact_secrets(f"eval 模型探测失败：{error}", [api_key]), file=sys.stderr)
        return 1
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


def _eval_compare(arguments) -> int:
    if len(arguments.run) < 2:
        print("eval compare 至少需要两个 --run", file=sys.stderr)
        return 2
    try:
        comparison = compare_runs(arguments.runs_dir, arguments.run[0], arguments.run[1]) if len(arguments.run) == 2 else compare_many_runs(arguments.runs_dir, arguments.run)
    except (OSError, ValueError) as error:
        print(f"比较失败：{error}", file=sys.stderr)
        return 1
    print(json.dumps(comparison, ensure_ascii=False, indent=2))
    return 0


def _export(arguments) -> int:
    store = RunStore(arguments.runs_dir)
    try:
        record = store.load_run(arguments.run_id)
        if record.result is None:
            raise ValueError("run 没有规划结果")
        tasks = record.result.tasks
        if arguments.task_id:
            tasks = [task for task in tasks if task.id == arguments.task_id]
            if not tasks:
                raise ValueError("未找到指定任务")
        for task in tasks:
            export_tasks(task, arguments.out)
    except (OSError, ValueError) as error:
        print(f"导出失败：{error}", file=sys.stderr)
        return 1
    print(f"已导出到 {arguments.out}")
    return 0


def _execution_adapter(arguments):
    if arguments.adapter == "fake":
        return get_adapter("fake"), []
    settings_store = SettingsStore(path=arguments.settings_file)
    saved, saved_key = settings_store.load()
    api_key = os.environ.get(arguments.api_key_env, "") or saved_key or ""
    if not api_key:
        raise ValueError(f"缺少 API Key：请设置 {arguments.api_key_env}")
    environment = {}
    if arguments.adapter == "claude":
        environment = {"ANTHROPIC_API_KEY": api_key, "ANTHROPIC_BASE_URL": saved.base_url}
    elif arguments.adapter == "codex":
        environment = {"OPENAI_API_KEY": api_key, "OPENAI_BASE_URL": saved.base_url}
    return get_adapter(arguments.adapter, AgentAdapterConfig(env=environment)), [api_key]


def _run(arguments) -> int:
    try:
        planning = PlanningResult.model_validate_json(arguments.spec.read_text(encoding="utf-8"))
        if planning.status != "ready" or not planning.tasks:
            raise ValueError("spec 必须处于 ready 且包含任务")
        adapter, secrets = _execution_adapter(arguments)
        run_id = arguments.spec.parent.name
        store = RunStore(arguments.runs_dir)
        execution = schedule_tasks(
            planning.tasks,
            arguments.repo,
            store.root / run_id,
            adapter,
            concurrency=arguments.concurrency,
            timeout=arguments.timeout,
            secrets=secrets,
            model_id=arguments.model_id,
            model_version=arguments.model_version,
            provider_mode=arguments.provider_mode,
            task_type=arguments.task_type,
        )
    except (OSError, ValueError, SettingsError, SecretStoreError) as error:
        print(redact_secrets(f"执行失败：{error}", [os.environ.get(arguments.api_key_env, "")]), file=sys.stderr)
        return 2
    print(execution.model_dump_json(indent=2))
    return 0 if execution.status == "completed" else 1


def _worktree(arguments) -> int:
    repo = arguments.repo.resolve()
    try:
        listed = subprocess.run(
            ["git", "-C", str(repo), "worktree", "list", "--porcelain"],
            check=True, capture_output=True, text=True, encoding="utf-8",
        ).stdout
    except subprocess.CalledProcessError as error:
        print(f"worktree 操作失败：{error.stderr}", file=sys.stderr)
        return 1
    paths = [Path(line[len("worktree "):]) for line in listed.splitlines() if line.startswith("worktree ")]
    if arguments.worktree_command == "list":
        for path in paths:
            print(path)
        return 0
    for path in paths:
        if path.resolve() == repo or not path.name.startswith(repo.name + "-wt-"):
            continue
        subprocess.run(
            ["git", "-C", str(repo), "worktree", "remove", "--force", str(path)],
            check=False, capture_output=True, text=True, encoding="utf-8",
        )
        print(path)
    return 0


def _merge(arguments) -> int:
    store = RunStore(arguments.runs_dir)
    run_dir = store.root / arguments.run_id
    try:
        planning = PlanningResult.model_validate_json((run_dir / "spec.json").read_text(encoding="utf-8"))
        execution = store.load_execution(arguments.run_id)
        if execution is None:
            raise ValueError("尚未执行任务")
        report = merge_run(
            arguments.repo,
            run_dir,
            planning.tasks,
            execution,
            validation_enabled=arguments.run_validation,
        )
    except (OSError, ValueError) as error:
        print(f"合并失败：{error}", file=sys.stderr)
        return 1
    print(report.model_dump_json(indent=2))
    return 0 if report.status == "applied" else 1


def _patch(arguments) -> int:
    store = RunStore(arguments.runs_dir)
    try:
        content = store.read_patch(arguments.run_id, arguments.task_id).decode("utf-8", errors="replace")
    except OSError as error:
        print(f"patch 读取失败：{error}", file=sys.stderr)
        return 1
    print(content, end="")
    return 0


def _runs(arguments: argparse.Namespace) -> int:
    store = RunStore(arguments.runs_dir)
    try:
        if arguments.runs_command == "list":
            for record in store.list_runs():
                status = record.result.status if record.result else "failed"
                print(f"{record.run_id}\t{status}\t{record.model}")
            return 0
        record = store.load_run(arguments.run_id)
        if arguments.runs_command == "show":
            print(record.model_dump_json(indent=2))
            return 0
        report = store.validate_edit(arguments.run_id)
        print("校验通过" if report.valid else "校验失败")
        return 0 if report.valid else 1
    except (OSError, ValueError) as error:
        print(f"run 操作失败：{error}", file=sys.stderr)
        return 1


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    try:
        arguments = parser.parse_args(argv)
    except SystemExit as error:
        return int(error.code or 0)

    if arguments.command is None:
        try:
            return launch_ui()
        except (ImportError, RuntimeError) as error:
            print(f"桌面界面启动失败：{error}", file=sys.stderr)
            return 1
    if arguments.command == "schema":
        if arguments.schema_command == "write":
            print(f"已生成：{write_schema()}")
            return 0
        print("schema 与 Pydantic 模型一致" if check_schema() else "schema 与 Pydantic 模型不一致或文件缺失")
        return 0 if check_schema() else 1
    if arguments.command == "plan":
        return _plan(arguments)
    if arguments.command == "eval":
        return _eval_compare(arguments) if arguments.eval_command == "compare" else _eval(arguments)
    if arguments.command == "export":
        return _export(arguments)
    if arguments.command == "run":
        return _run(arguments)
    if arguments.command == "worktree":
        return _worktree(arguments)
    if arguments.command == "merge":
        return _merge(arguments)
    if arguments.command == "patch":
        return _patch(arguments)
    return _runs(arguments)


if __name__ == "__main__":
    raise SystemExit(main())
