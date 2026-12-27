"""抽取结果后处理：别名归一、忠实性检查、与数据集字段的一致性标记、汇总成宽表。"""
import json
import re

from .skills_dict import SKILLS, normalize_skill

_WS = re.compile(r"\s+")


def _norm(text: str) -> str:
    return _WS.sub(" ", text.lower()).strip()


def check_faithfulness(skills: list[str], evidence: dict[str, str], text: str) -> dict:
    """每个技能必须有原文依据：evidence 引文在原文中，或技能名/别名出现在原文中。"""
    hay = _norm(text)
    unsupported, no_quote = [], []
    for skill in skills:
        quote = _norm(evidence.get(skill, ""))
        if quote and quote in hay:
            continue
        no_quote.append(skill)
        aliases = [skill.lower()]
        if skill in SKILLS:
            aliases += list(SKILLS[skill].aliases)
        if not any(_norm(a) in hay for a in aliases):
            unsupported.append(skill)
    return {"unsupported_skills": unsupported, "skills_without_quote": no_quote}


def evidence_to_dict(evidence) -> dict[str, str]:
    """模型输出 evidence 为 [{skill, quote}]，转成 {skill: quote}（后面的覆盖前面的）。"""
    out: dict[str, str] = {}
    for item in evidence or []:
        if isinstance(item, dict) and item.get("skill"):
            out[str(item["skill"])] = str(item.get("quote") or "")
    return out


def finalize_record(record: dict, job: dict) -> dict:
    """把 LLM 原始记录变成可分析记录。"""
    out = {
        "job_id": record["job_id"], "ok": record["ok"], "attempt": record["attempt"], "error": record["error"],
        "prompt_tokens": record["prompt_tokens"], "completion_tokens": record["completion_tokens"], "latency_ms": record["latency_ms"],
    }
    data = record.get("data")
    if not record["ok"] or not data:
        for col in ("role_family", "seniority", "education", "min_experience_years", "salary_min", "salary_max", "salary_period", "city", "remote"):
            out[col] = None
        out.update(skills=[], other_skills=[], evidence={}, unsupported_skills=[], skills_without_quote=[])
        return out

    skills = list(dict.fromkeys(data.get("skills") or []))
    other = []
    for s in data.get("other_skills") or []:
        canon = normalize_skill(s)
        if canon and canon not in skills:
            skills.append(canon)
        elif not canon:
            other.append(s)
    ev = evidence_to_dict(data.get("evidence"))
    faith = check_faithfulness(skills, ev, job.get("description") or "")
    out.update(
        role_family=data.get("role_family"), seniority=data.get("seniority"), education=data.get("education"),
        min_experience_years=data.get("min_experience_years"), salary_min=data.get("salary_min"), salary_max=data.get("salary_max"),
        salary_period=data.get("salary_period"), city=data.get("city"), remote=data.get("remote"),
        skills=skills, other_skills=other, evidence=ev,
        unsupported_skills=faith["unsupported_skills"], skills_without_quote=faith["skills_without_quote"],
    )
    # 与数据集字段的一致性（有则比）
    flags = []
    loc = (job.get("location") or "").split(",")[0].strip().lower()
    if out["city"] and loc and out["city"].strip().lower() != loc:
        flags.append("city_conflict")
    if job.get("remote_allowed") is not None and out["remote"]:
        expected = "remote" if bool(job["remote_allowed"]) else "onsite"
        if out["remote"] not in (expected, "hybrid"):
            flags.append("remote_conflict")
    out["flags"] = flags
    return out


def records_to_rows(records: list[dict]) -> list[dict]:
    """转成适合 Parquet/CSV 的扁平行（列表/字典转字符串）。"""
    rows = []
    for r in records:
        row = dict(r)
        row["skills"] = ";".join(r.get("skills") or [])
        row["other_skills"] = ";".join(r.get("other_skills") or [])
        row["unsupported_skills"] = ";".join(r.get("unsupported_skills") or [])
        row["skills_without_quote"] = ";".join(r.get("skills_without_quote") or [])
        row["evidence"] = json.dumps(r.get("evidence") or {}, ensure_ascii=False)
        row["flags"] = ";".join(r.get("flags") or [])
        row["n_skills"] = len(r.get("skills") or [])
        rows.append(row)
    return rows
