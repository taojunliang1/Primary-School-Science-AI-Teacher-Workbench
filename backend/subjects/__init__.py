"""Validated subject packages shared by chat, lesson planning and assessment."""
from copy import deepcopy
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

DEFAULT_SUBJECT = "primary-science"
ROOT = Path(__file__).resolve().parent


class Example(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=80)
    grade: str = Field(min_length=1, max_length=24)
    objectives: str = Field(min_length=1, max_length=4000)
    materials: str = Field(min_length=1, max_length=4000)


class SubjectPackage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-z][a-z0-9-]{1,47}$")
    name: str = Field(min_length=1, max_length=50)
    description: str = Field(min_length=1, max_length=240)
    grades: list[str] = Field(min_length=1, max_length=12)
    gradeAliases: list[str] = Field(default_factory=list, max_length=12)
    role: str = Field(min_length=1, max_length=500)
    safetyRules: list[str] = Field(min_length=1, max_length=12)
    teachingFocus: list[str] = Field(min_length=1, max_length=12)
    diagramPresets: list[str] = Field(max_length=32)
    rubricDimensions: list[str] = Field(min_length=3, max_length=6)
    example: Example

    @model_validator(mode="after")
    def check_package(self):
        from ..skill_runtime.diagram_presets import PRESETS
        if self.example.grade not in self.grades:
            raise ValueError("示例年级必须属于学科包")
        if set(self.diagramPresets) - PRESETS.keys():
            raise ValueError("学科包使用了不存在的科学图解")
        if len(set(self.diagramPresets)) != len(self.diagramPresets):
            raise ValueError("学科图解目录不允许重复")
        return self


@lru_cache(maxsize=1)
def _packages():
    packages = {}
    for path in sorted(ROOT.glob("*.json")):
        package = SubjectPackage.model_validate_json(path.read_text(encoding="utf-8"))
        if path.stem != package.id or package.id in packages:
            raise ValueError("学科包文件名与编号需要一致且唯一")
        packages[package.id] = package.model_dump()
    if DEFAULT_SUBJECT not in packages:
        raise ValueError("缺少默认小学科学学科包")
    return packages


def get_subject(subject_id=DEFAULT_SUBJECT):
    """Return a copy so a request cannot mutate the shared package registry."""
    try:
        return deepcopy(_packages()[subject_id])
    except (KeyError, TypeError) as exc:
        raise ValueError("未知学科，请重新选择已启用的学科包") from exc


def subject_catalog():
    keys = ("id", "name", "description", "grades", "example", "diagramPresets", "rubricDimensions")
    return [{key: deepcopy(package[key]) for key in keys}
            for package in sorted(_packages().values(), key=lambda entry: (entry["id"] != DEFAULT_SUBJECT, entry["name"]))]


def validate_subject_grade(subject_id, grade):
    package = get_subject(subject_id)
    # Existing primary lesson grade labels are user-defined and remain readable.
    if subject_id != DEFAULT_SUBJECT and grade not in package["grades"] + package["gradeAliases"]:
        raise ValueError("本学科包适用年级为：" + "、".join(package["grades"]))
    return package


def subject_prompt(subject_id=DEFAULT_SUBJECT):
    package = get_subject(subject_id)
    return "\n".join((
        f"【当前学科配置：{package['name']} / {package['id']}】",
        package["role"],
        "适用学段：" + "、".join(package["grades"]) + "。按教师实际年级调整，不因通用提示里的小学示例降低或混淆学段。",
        "教学重点：" + "；".join(package["teachingFocus"]),
        "实验与生命教育约束：" + "；".join(package["safetyRules"]),
        "本学科可用 visualPreset 目录：" + "、".join(package["diagramPresets"]) + "。只在科学对象与条件匹配时使用；目录没有的关系请自绘可编辑 diagram，不得套用不相关预设。",
        "可参照的评价维度：" + "、".join(package["rubricDimensions"]) + "。需结合本课目标和资料，不机械照抄，不代替原文依据。",
    ))
