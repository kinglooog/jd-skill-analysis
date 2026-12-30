"""RAG 上下文拼装：把用户画像、统计事实、检索到的相似 JD 压成一段上下文（约 1000–1800 token）。"""


def _pct(x) -> str:
    try:
        return f"{float(x) * 100:.1f}%"
    except (TypeError, ValueError):
        return str(x)


def _money(x) -> str:
    return f"${int(round(float(x))):,}"


def build_context(profile: dict, stats: dict, similar_jds: list[dict]) -> dict:
    """返回 {context: str, citations: [J1..], allowed_skills: [...], salary_values: [...]}.

    profile: role_family, city, education, years, user_skills
    stats: n_jobs, top_skills [{skill, share, jd_count}], combos [{skill_a, skill_b, support}],
           gap [{skill, share}], salary {median,p25,p75,salary_n,coverage}
    similar_jds: [{job_id, title, company, city, similarity, skills}]
    """
    lines = []
    prof = [f"岗位族={profile.get('role_family')}"]
    if profile.get("city"):
        prof.append(f"城市={profile['city']}")
    if profile.get("education"):
        prof.append(f"学历={profile['education']}")
    if profile.get("years") is not None:
        prof.append(f"工作年限={profile['years']}年")
    user_skills = list(profile.get("user_skills") or [])
    prof.append("已有技能=" + (", ".join(user_skills) if user_skills else "无"))
    lines.append("【用户画像】" + "；".join(prof))
    if user_skills:
        lines.append(f"注意：用户目前仅掌握这些技能：{', '.join(user_skills)}。CONTEXT 中出现的其他技能（市场高频技能、技能缺口、相似岗位要求等）用户尚未掌握，不能描述为已具备。")
    else:
        lines.append("注意：用户未填写已有技能，不能假设用户掌握任何技能。")

    n = stats.get("n_jobs", 0)
    lines.append(f"【市场统计（基于 {n} 条匹配岗位）】")
    top = stats.get("top_skills") or []
    lines.append("高频技能：" + " | ".join(f"{s['skill']} {_pct(s['share'])}" for s in top[:10]))
    gap = stats.get("gap") or []
    lines.append("用户技能缺口：" + (" | ".join(f"{g['skill']} {_pct(g['share'])}" for g in gap[:8]) if gap else "无（已覆盖全部高频技能）"))
    combos = stats.get("combos") or []
    if combos:
        lines.append("常见技能组合：" + " | ".join(f"{c['skill_a']}+{c['skill_b']}（同时出现 {_pct(c['support'])}）" for c in combos[:5]))
    sal = stats.get("salary") or {}
    salary_values = []
    if sal.get("median") is not None:
        for k in ("median", "p25", "p75"):
            if sal.get(k) is not None:
                salary_values.append(float(sal[k]))
        lines.append(
            f"薪资参考：中位数 {_money(sal['median'])}，P25 {_money(sal['p25'])}，P75 {_money(sal['p75'])}"
            f"（{sal.get('salary_n', 0)} 条有薪资，覆盖率 {_pct(sal.get('coverage', 0))}）"
        )
    else:
        lines.append("薪资参考：该条件下无足够薪资样本")

    cited_allowed = []
    if similar_jds:
        lines.append("【相似岗位（检索 Top-5）】")
        for i, jd in enumerate(similar_jds[:5], 1):
            tag = f"J{i}"
            cited_allowed.append(tag)
            skills = ", ".join(jd.get("skills") or []) or "未抽取到技能"
            extra = f" · 相似度 {jd['similarity']:.2f}" if jd.get("similarity") is not None else ""
            city = jd.get("city") or ""
            lines.append(f"[{tag}] {jd.get('title', '')} @ {jd.get('company', '') or '未知公司'} · {city}{extra} · 技能: {skills}")

    allowed_skills = []
    for s in top[:10]:
        if s["skill"] not in allowed_skills:
            allowed_skills.append(s["skill"])
    for g in gap[:8]:
        if g["skill"] not in allowed_skills:
            allowed_skills.append(g["skill"])
    for s in user_skills:
        if s and s not in allowed_skills:
            allowed_skills.append(s)

    return {"context": "\n".join(lines), "citations": cited_allowed, "allowed_skills": allowed_skills,
            "user_skills": user_skills, "salary_values": salary_values, "n_jobs": n}
