import argparse
import hashlib
import subprocess
import sys
from pathlib import Path


def validate_lock(path: Path) -> list[str]:
    packages = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "==" not in line or len(line.split("==", 1)[1].strip()) == 0:
            raise ValueError(f"requirements.lock 必须使用精确版本：{line}")
        packages.append(line.split("==", 1)[0].strip())
    if not packages:
        raise ValueError("requirements.lock 为空")
    return packages


def write_manifest(root: Path, output: Path) -> Path:
    lines = []
    for path in sorted(item for item in root.rglob("*") if item.is_file() and item != output):
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        lines.append(f"{digest}  {path.relative_to(root).as_posix()}")
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="校验锁文件、构建并生成 SHA-256 清单")
    parser.add_argument("--skip-build", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("dist/SHA256SUMS.txt"))
    arguments = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[1]
    try:
        packages = validate_lock(root / "requirements.lock")
        if not arguments.skip_build:
            subprocess.run(
                [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "AgentManager.spec"],
                cwd=root,
                check=True,
            )
        output = arguments.output if arguments.output.is_absolute() else root / arguments.output
        manifest = write_manifest(root / "dist" / "AgentManager", output)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"构建失败：{error}", file=sys.stderr)
        return 1
    print(f"locked_packages={len(packages)}")
    print(f"manifest={manifest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
