"""相似岗位检索（个性化查询页用）。"""
from .encoder import encode_query
from .store import query


def profile_text(role_family: str, city: str | None = None, education: str | None = None,
                 years: int | None = None, skills: list[str] | None = None) -> str:
    parts = [f"{role_family} job"]
    if city:
        parts.append(f"in {city}")
    if years is not None:
        parts.append(f"{years} years of experience")
    if education:
        parts.append(f"education: {education}")
    if skills:
        parts.append("skills: " + ", ".join(skills))
    return ", ".join(parts)


def build_where(role_family: str | None = None, city: str | None = None, max_years: int | None = None) -> dict | None:
    """Chroma where 过滤：None 表示不过滤。城市同时匹配抽取城市与数据集城市字段。"""
    conds = []
    if role_family:
        conds.append({"role_family_rule": {"$eq": role_family}})
    if city:
        conds.append({"$or": [{"city": {"$eq": city}}, {"city_raw": {"$eq": city}}]})
    if max_years is not None:
        conds.append({"$or": [{"min_experience_years": {"$lte": max_years}}, {"min_experience_years": None}]})
    if not conds:
        return None
    return conds[0] if len(conds) == 1 else {"$and": conds}


def search_similar(col, cfg: dict, profile: str, k: int = 5, where: dict | None = None) -> list[dict]:
    """返回 Top-K 相似 JD（含相似度 = 1 - 余弦距离）。"""
    q = encode_query(profile, cfg)
    res = query(col, q, k=k, where=where)
    out = []
    for jid, dist, meta, doc in zip(res["ids"], res["distances"], res["metadatas"], res["documents"]):
        out.append({"job_id": jid, "title": doc, "similarity": round(1 - dist, 3), "meta": meta})
    return out
