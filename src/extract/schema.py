"""抽取输出的 Pydantic 模型 → JSON Schema（交给 llama-server 做约束解码）。

注意 llama.cpp 的 JSON Schema → 语法转换器只支持一个子集，所以这里刻意：
- 薪资字段平铺到顶层（避免嵌套模型的 $ref / $defs）
- 可空字段用 `X | None`（生成 anyOf，已验证可用）
- 枚举用 Literal（生成 enum），技能限定在词典内
- evidence 用"内联对象数组"手工构造（同样避免 $ref），且 skill 的 enum 绑定候选集，
  防止模型在无约束的字典里枚举整个词典（真实数据上踩过的坑）
"""
from typing import Annotated, Literal

from pydantic import BaseModel, Field, ValidationError

from .skills_dict import SKILL_NAMES

RoleFamily = Literal[
    "Software Engineering", "Data Engineering", "Data Science / ML", "Data Analytics / BI",
    "Product / Project", "Design", "Marketing / Sales / Finance", "Other",
]
Seniority = Literal["intern", "entry", "mid", "senior", "lead"]
Education = Literal["high_school", "associate", "bachelor", "master", "phd"]
Remote = Literal["onsite", "hybrid", "remote"]
PayPeriod = Literal["hourly", "monthly", "yearly"]
SkillName = Literal[SKILL_NAMES]

ShortStr = Annotated[str, Field(max_length=30)]
Quote = Annotated[str, Field(max_length=120)]


class EvidenceItem(BaseModel):
    skill: str
    quote: str


class Extraction(BaseModel):
    """一条 JD 的抽取结果。未在原文明确提到的字段一律为 null。"""

    role_family: RoleFamily = Field(description="Job family of the posting")
    seniority: Seniority | None = Field(None, description="Seniority level if stated")
    skills: list[SkillName] = Field(max_length=15, description="Skills explicitly required or used in the job")
    other_skills: list[ShortStr] = Field(
        default_factory=list, max_length=8,
        description="Technical skills clearly stated but not in the candidate list (empty if none)",
    )
    education: Education | None = Field(None, description="Minimum education requirement if stated")
    min_experience_years: int | None = Field(None, ge=0, le=20, description="Minimum years of experience if stated")
    salary_min: float | None = Field(None, description="Salary lower bound in the stated currency, null if not stated")
    salary_max: float | None = Field(None, description="Salary upper bound in the stated currency, null if not stated")
    salary_period: PayPeriod | None = Field(None, description="Pay period of the stated salary")
    city: str | None = Field(None, max_length=60, description="City only (no state, no country), e.g. 'New York'")
    remote: Remote | None = Field(None, description="Work arrangement if stated")
    evidence: list[EvidenceItem] = Field(
        default_factory=list,
        description="One item per selected skill: the skill and a short quote (<= 12 words) from the text proving it",
    )


def extraction_schema(skill_enum: list[str] | None = None, max_skills: int = 15) -> dict:
    """给 llama-server 的 response_format.json_schema.schema 用。

    skill_enum: 技能枚举。传候选技能列表时，语法会强制模型只能从候选里选（受限选择，小模型更稳）；
    不传则用完整词典（开放列举，仅作消融对照）。max_skills 由语法强制，防止模型无限枚举。
    """
    schema = Extraction.model_json_schema()
    schema.pop("title", None)
    enum = list(skill_enum) if skill_enum else list(SKILL_NAMES)
    props = schema["properties"]
    props["skills"]["items"]["enum"] = enum
    props["skills"]["maxItems"] = max(1, min(max_skills, len(enum)))
    props["other_skills"]["maxItems"] = 8
    props["other_skills"]["items"]["maxLength"] = 30
    # evidence：内联对象数组，skill 只能是已选候选，quote 限长
    props["evidence"] = {
        "type": "array",
        "maxItems": props["skills"]["maxItems"],
        "items": {
            "type": "object",
            "properties": {"skill": {"type": "string", "enum": enum}, "quote": {"type": "string", "maxLength": 120}},
            "required": ["skill", "quote"],
        },
    }
    schema.pop("$defs", None)
    return schema


__all__ = ["Extraction", "EvidenceItem", "ValidationError", "extraction_schema"]


if __name__ == "__main__":
    import json

    s = extraction_schema(skill_enum=["SQL", "Tableau"], max_skills=12)
    print(json.dumps(s["properties"]["skills"]), "\n", json.dumps(s["properties"]["evidence"]))
