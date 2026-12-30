"""RAG 建议的 prompt 与输出 schema。"""

NONE_SENTINEL = "__none__"

SYSTEM_PROMPT = (
    "你是求职顾问。请严格依据 CONTEXT 中给出的事实，为这位求职者写一段中文建议（3–5 句）。\n"
    "规则：\n"
    "- 只能使用 CONTEXT 中的技能、薪资数字和岗位信息，不得编造 CONTEXT 之外的技能、薪资、公司或数据；\n"
    "- 用户「已具备 / 已掌握 / 已有」的技能只能来自 CONTEXT 的【用户画像】里的“已有技能”列表；"
    "绝不能把市场高频技能、技能缺口或相似岗位要求说成用户已经掌握；\n"
    "- 建议优先补的技能应从【用户技能缺口】中选择；\n"
    "- 建议要包含：最该优先补哪些技能、如何学习或实践、薪资预期；\n"
    "- 引用某条相似岗位作为依据时，在句末标注编号，如 [J1]；\n"
    "- 只输出 JSON 对象。"
)

USER_PROMPT = "CONTEXT:\n{context}\n\n请基于以上信息生成个性化建议 JSON。"

# 消融对照：无检索上下文，仅给用户画像
NAIVE_SYSTEM_PROMPT = (
    "你是求职顾问。请为这位求职者写一段中文建议（3–5 句）：最该补什么技能、怎么补、薪资预期。\n"
    "只输出 JSON 对象。"
)
NAIVE_USER_PROMPT = "用户画像：{profile}\n\n请给出你的建议 JSON。"


def build_rag_messages(context: str, correction: str | None = None) -> list[dict]:
    msgs = [{"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": USER_PROMPT.format(context=context)}]
    if correction:
        msgs.append({"role": "user", "content": correction})
    return msgs


def build_naive_messages(profile_line: str, correction: str | None = None) -> list[dict]:
    msgs = [{"role": "system", "content": NAIVE_SYSTEM_PROMPT},
            {"role": "user", "content": NAIVE_USER_PROMPT.format(profile=profile_line)}]
    if correction:
        msgs.append({"role": "user", "content": correction})
    return msgs


def rag_schema(allowed_skills: list[str], allowed_citations: list[str]) -> dict:
    """传给 llama-server 的 JSON Schema：focus_skills / cited 的 enum 绑定到上下文允许集合。"""
    enum_skills = allowed_skills or [NONE_SENTINEL]
    enum_cited = allowed_citations or [NONE_SENTINEL]
    return {
        "type": "object",
        "properties": {
            "advice": {"type": "string", "maxLength": 600},
            "focus_skills": {"type": "array", "maxItems": 5, "items": {"type": "string", "enum": enum_skills}},
            "cited": {"type": "array", "maxItems": 5, "items": {"type": "string", "enum": enum_cited}},
        },
        "required": ["advice", "focus_skills", "cited"],
    }
