import re
import sys
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field


class SkillError(ValueError):
    pass


class SkillMetadata(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    name: str
    description: str = Field(min_length=1, max_length=1024)


def default_skills_root() -> Path:
    bundle = getattr(sys, "_MEIPASS", None)
    return Path(bundle) / "skills" if bundle else Path(__file__).resolve().parents[2] / "skills"


def _frontmatter(path: Path) -> tuple[dict, list[str]]:
    with path.open("r", encoding="utf-8") as handle:
        if handle.readline().strip() != "---":
            raise SkillError(f"{path} 缺少 frontmatter 开始标记")
        lines: list[str] = []
        for line in handle:
            if line.strip() == "---":
                break
            lines.append(line)
        else:
            raise SkillError(f"{path} 缺少 frontmatter 结束标记")
    try:
        payload = yaml.safe_load("".join(lines))
    except yaml.YAMLError as error:
        raise SkillError(f"{path} frontmatter 不是合法 YAML") from error
    if not isinstance(payload, dict):
        raise SkillError(f"{path} frontmatter 必须是对象")
    return payload, lines


class SkillCatalog:
    def __init__(self, root: Path | None = None):
        self.root = root or default_skills_root()

    def _path(self, name: str) -> Path:
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
            raise SkillError("Skill name 只能使用小写字母、数字和连字符")
        return self.root / name / "SKILL.md"

    def metadata(self, name: str) -> SkillMetadata:
        path = self._path(name)
        if not path.is_file():
            raise SkillError(f"Skill 不存在：{name}")
        payload, _ = _frontmatter(path)
        if set(payload) != {"name", "description"}:
            raise SkillError(f"{path} frontmatter 只能包含 name 和 description")
        if payload["name"] != name:
            raise SkillError(f"{path} name 必须与目录名一致")
        description = payload["description"]
        if not isinstance(description, str):
            raise SkillError(f"{path} description 必须是字符串")
        if len(re.findall(r"[。！？]", description)) != 2 or description[-1] not in "。！？":
            raise SkillError(f"{path} description 必须恰好是两句话")
        return SkillMetadata(name=payload["name"], description=description)

    def list_metadata(self) -> list[SkillMetadata]:
        if not self.root.is_dir():
            return []
        names = sorted(path.parent.name for path in self.root.glob("*/SKILL.md"))
        return [self.metadata(name) for name in names]

    def load_body(self, name: str) -> str:
        path = self._path(name)
        self.metadata(name)
        with path.open("r", encoding="utf-8") as handle:
            if handle.readline().strip() != "---":
                raise SkillError(f"{path} 缺少 frontmatter")
            for line in handle:
                if line.strip() == "---":
                    return handle.read()
        raise SkillError(f"{path} 缺少 frontmatter 结束标记")
