"""相似去重：分块余弦相似度 → 阈值 → Union-Find 连通分量 → 审计表。"""
import os
import re
import time

import numpy as np
import pandas as pd

from ..common import abspath, get_logger

log = get_logger(__name__)

# 标题里的修饰词：比较标题是否"同一岗位"时忽略
_TITLE_STOP = {"senior", "sr", "jr", "junior", "remote", "onsite", "on", "site", "hybrid", "ii", "iii", "iv", "p", "t", "pt",
               "full", "time", "part", "temporary", "contract", "intern", "internship", "lead", "principal", "staff",
               "associate", "assistant", "entry", "level", "the", "and", "for", "of", "in", "at", "a", "an", "-"}


def title_tokens(title: str) -> set[str]:
    toks = re.findall(r"[a-z0-9+#]+", (title or "").lower())
    return {t for t in toks if t not in _TITLE_STOP}


def same_title(a: str, b: str) -> bool:
    ta, tb = title_tokens(a), title_tokens(b)
    if not ta or not tb:
        return False
    if ta <= tb or tb <= ta:
        return True
    return len(ta & tb) / len(ta | tb) >= 0.5


class UnionFind:
    def __init__(self, n: int):
        self.p = list(range(n))

    def find(self, x: int) -> int:
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.p[rb] = ra


def find_clusters(vecs: np.ndarray, titles: list[str] | None = None, threshold: float = 0.95,
                 block: int = 1000) -> tuple[np.ndarray, list[tuple[int, int, float]]]:
    """返回 (每条记录的簇标签, 相似对列表[(i, j, sim)])。vecs 需已 L2 归一化。

    传入 titles 时启用标题闸门：描述相似 + 标题指同一岗位（词集合 Jaccard ≥ 0.5）才算重复，
    避免同一公司模板化 JD 把不同岗位合并掉。
    """
    n = len(vecs)
    uf = UnionFind(n)
    pairs: list[tuple[int, int, float]] = []
    t0 = time.time()
    for s in range(0, n, block):
        e = min(s + block, n)
        sim = vecs[s:e] @ vecs.T  # (block, n)
        sim[np.arange(e - s), np.arange(s, e)] = -1.0  # 去掉自身
        rows, cols = np.where(sim >= threshold)
        for r, c in zip(rows, cols):
            i, j = int(s + r), int(c)
            if i < j and (titles is None or same_title(titles[i], titles[j])):
                pairs.append((i, j, float(sim[r, c])))
                uf.union(i, j)
    labels = np.array([uf.find(i) for i in range(n)])
    log.info("相似对计算 %d 条，阈值 %.2f，%d 对，%.1f 秒", n, threshold, len(pairs), time.time() - t0)
    return labels, pairs


def dedupe(df: pd.DataFrame, vecs: np.ndarray, threshold: float = 0.95) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """返回 (标注表, 审计表, 相似对抽样表)。

    每个簇保留描述最长的一条作为代表进入抽取；其余标记 duplicate_of。
    """
    labels, pairs = find_clusters(vecs, titles=df["title"].tolist(), threshold=threshold)
    out = df[["job_id", "title", "desc_len", "posting_date"]].copy()
    out["cluster_id"] = labels
    out["cluster_size"] = out.groupby("cluster_id")["job_id"].transform("size")
    out = out.sort_values(["cluster_id", "desc_len"], ascending=[True, False])
    rep = out.groupby("cluster_id")["job_id"].transform("first")
    out["is_representative"] = out["job_id"] == rep
    rep_map = out[out["is_representative"]].set_index("cluster_id")["job_id"]
    out["duplicate_of"] = [None if r else rep_map[c] for r, c in zip(out["is_representative"], out["cluster_id"])]
    out = out.sort_index().reset_index(drop=True)

    n_clusters = int(out["cluster_id"].nunique())
    audit = pd.DataFrame([
        {"rows": len(out), "clusters": n_clusters, "duplicates": len(out) - n_clusters,
         "dup_ratio": round((len(out) - n_clusters) / len(out), 4),
         "clusters_size_ge2": int((out.groupby("cluster_id").size() >= 2).sum()),
         "max_cluster_size": int(out["cluster_size"].max()), "threshold": threshold},
    ])
    by_title = out[out["is_representative"]].set_index("job_id")["title"]
    pairs_df = pd.DataFrame([(df["job_id"].iloc[i], df["job_id"].iloc[j], round(s, 4),
                              str(df["title"].iloc[i])[:60], str(df["title"].iloc[j])[:60]) for i, j, s in pairs],
                            columns=["job_id_a", "job_id_b", "similarity", "title_a", "title_b"])
    return out, audit, pairs_df


def save_outputs(out: pd.DataFrame, audit: pd.DataFrame, pairs_df: pd.DataFrame, cfg: dict) -> dict[str, str]:
    proc = abspath(cfg["paths"]["processed"])
    os.makedirs(proc, exist_ok=True)
    paths = {
        "labels": os.path.join(proc, "dedupe.parquet"),
        "audit": abspath(os.path.join(cfg["paths"]["outputs"], "dedupe_audit.csv")),
        "pairs": abspath(os.path.join(cfg["paths"]["outputs"], "dedupe_pairs.csv")),
    }
    out.to_parquet(paths["labels"], index=False)
    audit.to_csv(paths["audit"], index=False, encoding="utf-8-sig")
    pairs_df.to_csv(paths["pairs"], index=False, encoding="utf-8-sig")
    return paths
