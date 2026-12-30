"""RAG 建议校验与模板回退。"""
import re

from ..extract.skills_dict import normalize_skill, keyword_hits

_SALARY_RE = re.compile(r"(?:\$|￥|¥)\s?([0-9][0-9,]*(?:\.\d+)?)\s*(k|K|千|万)?")


def validate_advice(obj: dict, info: dict) -> tuple[bool, list[str]]:
    """校验建议是否只引用了上下文中的事实。

    info 来自 src.rag.context.build_context：allowed_skills / citations / salary_values
    """
    errors: list[str] = []
    advice = str(obj.get("advice") or "").strip()
    focus = [s for s in (obj.get("focus_skills") or []) if s and s != "__none__"]
    cited = [c for c in (obj.get("cited") or []) if c and c != "__none__"]
    allowed_skills = set(info.get("allowed_skills") or [])
    allowed_cit = set(info.get("citations") or [])

    if len(advice) < 10:
        errors.append("advice too short")
    if len(advice) > 600:
        errors.append("advice too long")
    for c in cited:
        if allowed_cit and c not in allowed_cit:
            errors.append(f"cited id outside context: {c}")
    if not allowed_cit and cited:
        errors.append("cited ids present but no similar jobs were provided")
    for m in re.findall(r"\[(J\d+)\]", advice):
        if allowed_cit and m not in allowed_cit:
            errors.append(f"citation in text outside context: [{m}]")
    for s in focus:
        if allowed_skills and s not in allowed_skills:
            errors.append(f"focus skill outside context: {s}")
    # 自由文本里提到的技能词（规范名/别名）必须属于上下文允许的集合
    if allowed_skills:
        mentioned = keyword_hits(advice)
        outside = sorted(mentioned - allowed_skills)
        if outside:
            errors.append(f"skills in advice outside context: {outside}")
    # 不能把用户画像里没有的技能说成用户“已具备/已掌握/已有”
    user_skills = set(info.get("user_skills") or [])
    claim_re = re.compile(r"(?:您|你)(?:已经|已|目前)?(?:具备|掌握|拥有|会|精通|熟悉)|已具备|已有|已掌握|现有技能|现有的")
    for sent in re.split(r"[。！？!?；;，,\n]", advice):
        if not sent.strip() or not claim_re.search(sent):
            continue
        mentioned = keyword_hits(sent)
        if not mentioned:
            continue
        outside = sorted(mentioned - user_skills)
        if outside:
            errors.append(f"claims user already has skills not in profile: {outside}")
    # 薪资数字必须与上下文的统计值一致（允许 2% 误差）
    sal_vals = info.get("salary_values") or []
    for num, unit in _SALARY_RE.findall(advice):
        try:
            val = float(num.replace(",", ""))
        except ValueError:
            continue
        if unit in ("k", "K", "千"):
            val *= 1000
        elif unit == "万":
            val *= 10000
        if sal_vals and not any(abs(val - sv) <= max(1.0, sv * 0.02) for sv in sal_vals):
            errors.append(f"salary number not in context: {num}{unit or ''}")
    return (len(errors) == 0), errors


def template_advice(profile: dict, stats: dict, similar_jds: list[dict]) -> dict:
    """确定性模板回退：用统计事实拼一段中文建议（不调用模型）。"""
    top = stats.get("top_skills") or []
    gap = stats.get("gap") or []
    sal = stats.get("salary") or {}
    parts = []
    n = stats.get("n_jobs", 0)
    if top:
        top3 = "、".join(f"{s['skill']}（{s['share'] * 100:.0f}%）" for s in top[:3])
        parts.append(f"基于 {n} 条匹配岗位，最常要求的技能是 {top3}。")
    if gap:
        g3 = "、".join(g["skill"] for g in gap[:3])
        parts.append(f"你目前缺少 {g3}，建议优先补 {gap[0]['skill']}，再补 {gap[1]['skill'] if len(gap) > 1 else ''}".rstrip("，再补 ") + "。")
    else:
        parts.append("你的已有技能已覆盖主要高频要求，可以继续用项目经验巩固。")
    if sal.get("median") is not None:
        parts.append(f"该条件下薪资中位数约 ${int(sal['median']):,}（基于 {sal.get('salary_n', 0)} 条有薪资岗位，覆盖率 {sal.get('coverage', 0) * 100:.0f}%）。")
    else:
        parts.append("该条件下薪资样本不足，暂无法给出可靠的薪资参考。")
    if similar_jds:
        jd = similar_jds[0]
        parts.append(f"可参考相似岗位「{jd.get('title', '')}」（{jd.get('city', '')}）的要求来准备。")
    return {"advice": "".join(parts), "focus_skills": [g["skill"] for g in gap[:3]],
            "cited": [], "source": "template", "errors": []}
