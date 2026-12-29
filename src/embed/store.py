"""Chroma 持久化集合。embedding_function=None：向量全部由我们自己算，避免 Chroma 联网下载默认模型。"""
import os

import numpy as np
import pandas as pd

from ..common import abspath, get_logger

log = get_logger(__name__)
COLLECTION = "jd_postings"  # Chroma 要求集合名 3–512 个字符


def get_collection(cfg: dict, reset: bool = False):
    import chromadb

    path = abspath(cfg["paths"]["vectorstore"])
    os.makedirs(path, exist_ok=True)
    client = chromadb.PersistentClient(path=path)
    if reset:
        try:
            client.delete_collection(COLLECTION)
        except Exception:  # noqa: BLE001
            pass
    col = client.get_or_create_collection(COLLECTION, metadata={"hnsw:space": "cosine"}, embedding_function=None)
    return client, col


def _meta(row) -> dict:
    def g(k):
        v = row.get(k)
        try:
            if v is None or pd.isna(v):  # 覆盖 NaN 与 pandas 的 pd.NA
                return None
        except (TypeError, ValueError):
            pass
        return v.item() if hasattr(v, "item") else v

    meta = {k: g(k) for k in ("title", "role_family_rule", "city_raw", "state_or_country", "formatted_work_type",
                              "min_salary", "med_salary", "max_salary", "normalized_salary", "posting_date", "sample_weight")}
    meta["remote_allowed"] = None if g("remote_allowed") is None else int(g("remote_allowed"))
    meta["posting_date"] = str(meta["posting_date"])[:10] if meta["posting_date"] else None
    meta["desc_len"] = int(g("desc_len") or 0)
    return meta


def build_store(df, vecs: np.ndarray, cfg: dict, reset: bool = True, extracted: dict[str, dict] | None = None) -> int:
    """写入/覆盖集合；extracted 可选：{job_id: {city, min_experience_years, education, remote, skills}} 用于过滤。"""
    client, col = get_collection(cfg, reset=reset)
    ids = df["job_id"].astype(str).tolist()
    metas = []
    for _, row in df.iterrows():
        m = _meta(row)
        ext = (extracted or {}).get(str(row["job_id"]))
        if ext:
            m.update({k: ext.get(k) for k in ("city", "min_experience_years", "education", "remote")})
            m["skills"] = ",".join(ext.get("skills") or [])[:500]
        metas.append({k: v for k, v in m.items() if v is not None})
    docs = [str(t)[:300] for t in df["title"].tolist()]
    # Chroma 单次 upsert 最多 5461 条，分批写入
    batch = 2000
    for s in range(0, len(ids), batch):
        e = s + batch
        col.upsert(ids=ids[s:e], embeddings=vecs[s:e].tolist(), documents=docs[s:e], metadatas=metas[s:e])
    n = col.count()
    log.info("Chroma 集合 '%s' 写入 %d 条（dim=%d）", COLLECTION, n, vecs.shape[1])
    return n


def query(col, qvec: np.ndarray, k: int = 5, where: dict | None = None) -> dict:
    """相似检索；返回 {ids, distances, metadatas, documents}。"""
    res = col.query(query_embeddings=[qvec.tolist()], n_results=k, where=where or None, include=["metadatas", "documents", "distances"])
    return {"ids": res["ids"][0], "distances": res["distances"][0], "metadatas": res["metadatas"][0], "documents": res["documents"][0]}
