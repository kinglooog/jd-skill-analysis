"""个性化查询核心逻辑（不依赖 Streamlit，方便单测与 RAG 评测复用）。

输入：目标城市（可选）、岗位族（必填）、学历（可选）、工作年限（可选）、已有技能
输出：
  1. 技能需求 Top 10 与常见技能组合
  2. 薪资中位数与四分位区间（附样本量与覆盖率）
  3. 技能差距清单
  4. Chroma 检索的 Top-K 相似真实 JD
  5. 可选：RAG 个性化建议
"""
import os

import numpy as np
import pandas as pd

from src.common import abspath, get_logger
from src.extract.skills_dict import SKILLS
from src.rag.generate import generate_advice

log = get_logger(__name__)

EDU_RANK = {"high_school": 1, "associate": 2, "bachelor": 3, "master": 4, "phd": 5}
MIN_SAMPLE = 30


def _edu_rank(series: pd.Series) -> pd.Series:
    return series.map(lambda x: EDU_RANK.get(str(x).lower(), 0) if pd.notna(x) else 0).astype(int)


def filter_jobs(df: pd.DataFrame, role_family: str, city: str | None = None, education: str | None = None,
                years: int | None = None) -> tuple[pd.DataFrame, list[str]]:
    """筛选：role_family 必填；其余可选；样本 < 30 时按 city → education → years 顺序逐级放宽。"""
    notes: list[str] = []
    base = df[df["role_family_rule"] == role_family]
    conds = []
    if city:
        conds.append(("city", base["city_clean"] == city))
    if education:
        rank = EDU_RANK.get(education.lower(), 0)
        conds.append(("education", _edu_rank(base["education"]) <= rank))
    if years is not None:
        exp = pd.to_numeric(base["min_experience_years"], errors="coerce")
        conds.append(("years", exp.isna() | (exp <= years)))

    def apply(active):
        mask = pd.Series(True, index=base.index)
        for name, m in active:
            mask &= m
        return base[mask]

    res = apply(conds)
    if len(res) >= MIN_SAMPLE:
        return res, notes

    active = list(conds)
    for name, _ in conds:
        if len(res) >= MIN_SAMPLE or not active:
            break
        if name == "city":
            active = [c for c in active if c[0] != "city"]
            notes.append("该城市样本不足（<30），已放宽城市限制")
        elif name == "education":
            active = [c for c in active if c[0] != "education"]
            notes.append("样本不足，已放宽学历限制")
        elif name == "years":
            active = [c for c in active if c[0] != "years"]
            notes.append("样本不足，已放宽工作年限限制")
        res = apply(active)
    if len(res) < MIN_SAMPLE and conds:
        # 最后放宽到整个岗位族
        res = base
    return res, notes


def compute_stats(df_f: pd.DataFrame, user_skills: list[str], top_n: int = 10, combo_n: int = 5) -> dict:
    """在筛选后的数据上计算技能 Top10、组合、薪资、差距清单。"""
    from src.analyze.common import skill_matrix

    n = len(df_f)
    user_set = set(user_skills or [])
    out: dict = {"n_jobs": n, "top_skills": [], "combos": [], "gap": [], "salary": {"median": None, "p25": None, "p75": None, "salary_n": 0, "coverage": 0.0}}
    if n == 0:
        return out
    X = skill_matrix(df_f)
    if X.shape[1]:
        share = X.mean(axis=0).sort_values(ascending=False)
        top = []
        for skill, s in share.head(top_n).items():
            if s <= 0:
                continue
            top.append({"skill": skill, "share": round(float(s), 4), "jd_count": int(X[skill].sum())})
        out["top_skills"] = top
        out["gap"] = [t for t in top if t["skill"] not in user_set]

        # 技能组合：在 Top 15 技能里找同时出现比例最高的 pair
        top_names = share.head(15).index.tolist()
        if len(top_names) >= 2:
            Xt = X[top_names].astype(float)
            V = Xt.values
            co = V.T @ V / n
            pairs = []
            for i in range(len(top_names)):
                for j in range(i + 1, len(top_names)):
                    sup = co[i, j]
                    if sup >= 0.05:
                        lift = sup / max(share[top_names[i]] * share[top_names[j]], 1e-9)
                        pairs.append({"skill_a": top_names[i], "skill_b": top_names[j],
                                      "support": round(float(sup), 4), "lift": round(float(lift), 2),
                                      "jd_count": int((V[:, i] * V[:, j]).sum())})
            pairs.sort(key=lambda x: (-x["support"], -x["lift"]))
            out["combos"] = pairs[:combo_n]

    sal = df_f["salary"].dropna()
    if len(sal):
        out["salary"] = {
            "median": float(sal.median()), "p25": float(sal.quantile(0.25)), "p75": float(sal.quantile(0.75)),
            "salary_n": int(len(sal)), "coverage": round(len(sal) / n, 4),
        }
    return out


def retrieve_similar(df: pd.DataFrame, cfg: dict, profile: dict, k: int = 5, col=None) -> list[dict]:
    """Chroma 检索相似 JD，回连结构化表拿公司/技能/年限等，并做年限/学历后过滤。"""
    from src.embed.encoder import encode_query
    from src.embed.retrieval import profile_text
    from src.embed.store import get_collection

    try:
        if col is None:
            _, col = get_collection(cfg)
        where = {"role_family_rule": {"$eq": profile["role_family"]}}
        if profile.get("city"):
            where = {"$and": [{"role_family_rule": {"$eq": profile["role_family"]}},
                              {"city_raw": {"$eq": profile["city"]}}]}
        qtext = profile_text(profile["role_family"], profile.get("city"), profile.get("education"),
                             profile.get("years"), profile.get("user_skills"))
        q = encode_query(qtext, cfg)

        def _query(w):
            return col.query(query_embeddings=[q.tolist()], n_results=50, where=w,
                             include=["metadatas", "documents", "distances"])

        res = _query(where)
        # 若城市过滤下结果太少，退回到仅岗位族过滤
        if profile.get("city") and len(res["ids"][0]) < k:
            res = _query({"role_family_rule": {"$eq": profile["role_family"]}})
    except Exception as exc:  # noqa: BLE001
        log.warning("Chroma 检索失败: %s", exc)
        return []
    ids, dists, docs = res["ids"][0], res["distances"][0], res["documents"][0]
    by_id = df.set_index("job_id")
    strict, fallback = [], []
    for jid, dist, doc in zip(ids, dists, docs):
        if jid not in by_id.index:
            continue
        row = by_id.loc[jid]
        item = {
            "job_id": str(jid), "title": str(row.get("title") or doc),
            "company": str(row.get("company_name") or ""), "city": str(row.get("city_raw") or ""),
            "similarity": round(float(1 - dist), 3),
            "skills": list(row.get("skills_list") or []),
            "min_experience_years": None if pd.isna(row.get("min_experience_years")) else int(row["min_experience_years"]),
            "education": None if pd.isna(row.get("education")) else str(row.get("education")),
        }
        fallback.append(item)
        # 年限 / 学历后过滤（不满足者进入 fallback，样本不足时补齐）
        ok = True
        if profile.get("years") is not None and item["min_experience_years"] is not None and item["min_experience_years"] > int(profile["years"]) + 1:
            ok = False
        if profile.get("education") and item["education"]:
            if EDU_RANK.get(item["education"].lower(), 0) > EDU_RANK.get(profile["education"].lower(), 0):
                ok = False
        if ok:
            strict.append(item)
        if len(strict) >= k:
            break
    out = strict[:k]
    if len(out) < k:
        seen = {x["job_id"] for x in out}
        for item in fallback:
            if item["job_id"] not in seen:
                out.append(item)
                seen.add(item["job_id"])
            if len(out) >= k:
                break
    return out[:k]


def run_query(df: pd.DataFrame, cfg: dict, role_family: str, city: str | None = None, education: str | None = None,
              years: int | None = None, user_skills: list[str] | None = None, with_advice: bool = False,
              retrieve: bool = True) -> dict:
    """完整个性化查询；with_advice=True 时调用 0.8B RAG 建议。"""
    user_skills = user_skills or []
    df_f, notes = filter_jobs(df, role_family, city, education, years)
    stats = compute_stats(df_f, user_skills)
    similar = retrieve_similar(df, cfg, {"role_family": role_family, "city": city, "education": education,
                                         "years": years, "user_skills": user_skills}) if retrieve else []
    result = {"n_jobs": len(df_f), "relax_notes": notes, "stats": stats, "similar_jds": similar,
              "profile": {"role_family": role_family, "city": city, "education": education, "years": years, "user_skills": user_skills}}
    if with_advice:
        result["advice"] = generate_advice(result["profile"], stats, similar, cfg)
    return result
