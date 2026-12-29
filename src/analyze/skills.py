"""技能需求分析：加权渗透率（总体 + 分岗位族）。"""
import pandas as pd

from .common import skill_matrix, weighted_rate


def skill_tables(df: pd.DataFrame, top: int = 30) -> dict[str, pd.DataFrame]:
    X = skill_matrix(df)
    if X.shape[1] == 0:
        return {"skill_top": pd.DataFrame(), "skill_by_role": pd.DataFrame()}
    w = df["sample_weight"].to_numpy()
    rate_w = weighted_rate(X, w)
    counts = X.sum(axis=0)

    top_df = pd.DataFrame({
        "skill": rate_w.index,
        "jd_count": counts.reindex(rate_w.index).astype(int).values,
        "weighted_share": rate_w.round(4).values,
        "unweighted_share": (counts / len(df)).round(4).reindex(rate_w.index).values,
    }).sort_values("weighted_share", ascending=False).head(top)
    top_df["rank"] = range(1, len(top_df) + 1)

    rows = []
    for role, g in df.groupby("role_family_rule"):
        if len(g) < 10:
            continue
        Xg = X.loc[g.index]
        n = len(g)
        r = (Xg.sum(axis=0) / n)
        r = r[r > 0].sort_values(ascending=False).head(15)
        for rank, (skill, share) in enumerate(r.items(), 1):
            rows.append({"role_family": role, "rank": rank, "skill": skill,
                         "share": round(float(share), 4), "jd_count": int(Xg[skill].sum()), "group_n": n})
    by_role = pd.DataFrame(rows)
    return {"skill_top": top_df, "skill_by_role": by_role}
