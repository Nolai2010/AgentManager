import argparse
import json
import sys
import tempfile
from pathlib import Path

from .models import planning_json_schema


def default_schema_path() -> Path:
    bundle = getattr(sys, "_MEIPASS", None)
    root = Path(bundle) if bundle else Path(__file__).resolve().parents[2]
    return root / "schemas" / "planning-result.schema.json"


def schema_text() -> str:
    return json.dumps(planning_json_schema(), ensure_ascii=False, indent=2) + "\n"


def write_schema(path: Path | None = None) -> Path:
    target = path or default_schema_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=target.parent, suffix=".tmp", delete=False
    ) as handle:
        handle.write(schema_text())
        temporary = Path(handle.name)
    temporary.replace(target)
    return target


def check_schema(path: Path | None = None) -> bool:
    target = path or default_schema_path()
    try:
        return json.loads(target.read_text(encoding="utf-8")) == planning_json_schema()
    except (OSError, json.JSONDecodeError):
        return False


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="检查或生成 Pydantic 传输 schema")
    parser.add_argument("--write", action="store_true", help="从 Pydantic 重新生成 schema")
    args = parser.parse_args(argv)
    if args.write:
        target = write_schema()
        print(f"已生成：{target}")
        return 0
    if check_schema():
        print("schema 与 Pydantic 模型一致")
        return 0
    print("schema 与 Pydantic 模型不一致或文件缺失")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
