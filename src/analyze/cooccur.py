"""技能组合：支持度 support + 提升度 lift（加权），Pair 与 Triple。"""
from itertools import combinations

import numpy as np
import pandas as pd

from .common import skill_matrix, weighted_rate


def cooccurrence_tables(df: pd.DataFrame, min_support: float = 0.01, top_pairs: int = 80,
                        top_triples: int = 30, min_skill_share: float = 0.02) -> dict[str, pd.DataFrame]:
    X = skill_matrix(df)
    if X.shape[1] < 2:
        return {"skill_pairs": pd.DataFrame(), "skill_triples": pd.DataFrame()}
    w = df["sample_weight"].to_numpy(dtype=float)
    wsum = w.sum()
    vals = X.values.astype(float)
    p = weighted_rate(X, w).to_dict()
    # 只保留加权渗透率 >= min_skill_share 的技能，控制组合数量
    keep = [c for c in X.columns if p[c] >= min_skill_share]
    if len(keep) < 2:
        keep = list(X.columns)
    Xk = X[keep]
    V = Xk.values.astype(float)
    # 加权支持度矩阵：co[a,b] = sum_i w_i * x_ia * x_ib / wsum
    co = (V * w[:, None]).T @ V / wsum
    names = list(Xk.columns)
    pair_rows = []
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            s = co[i, j]
            if s < min_support:
                continue
            lift = s / max(p[names[i]] * p[names[j]], 1e-9)
            pair_rows.append({"skill_a": names[i], "skill_b": names[j], "support": round(float(s), 4),
                              "lift": round(float(lift), 2), "jd_count": int((V[:, i] * V[:, j]).sum())})
    pairs = pd.DataFrame(pair_rows)
    if len(pairs):
        pairs = pairs.sort_values(["lift", "support"], ascending=False).head(top_pairs)

    # Triple：仅在按加权渗透率前 25 的技能上做
    top25 = sorted(keep, key=lambda s: p[s], reverse=True)[:25]
    tri_rows = []
    if len(top25) >= 3:
        Xt = X[top25].values.astype(float)
        idx = {s: k for k, s in enumerate(top25)}
        wt = w / wsum
        for a, b, c in combinations(top25, 3):
            ia, ib, ic = idx[a], idx[b], idx[c]
            m = Xt[:, ia] * Xt[:, ib] * Xt[:, ic]
            s = float((m * w).sum() / wsum)
            if s < min_support:
                continue
            lift = s / max(p[a] * p[b] * p[c], 1e-9)
            tri_rows.append({"skill_a": a, "skill_b": b, "skill_c": c, "support": round(s, 4),
                             "lift": round(float(lift), 2), "jd_count": int(m.sum())})
    triples = pd.DataFrame(tri_rows).sort_values(["support", "lift"], ascending=False).head(top_triples) if tri_rows else pd.DataFrame()
    return {"skill_pairs": pairs, "skill_triples": triples}
