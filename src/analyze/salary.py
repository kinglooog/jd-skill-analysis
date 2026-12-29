"""薪资分析：按岗位族/城市/经验分布 + 岗位内技能薪资溢价。"""
import numpy as np
import pandas as pd

from .common import skill_matrix


def _stats(s: pd.Series) -> dict:
    s = s.dropna()
    return {"salary_n": int(s.count()), "median": round(float(s.median()), 0) if len(s) else None,
            "mean": round(float(s.mean()), 0) if len(s) else None,
            "p25": round(float(s.quantile(0.25)), 0) if len(s) else None,
            "p75": round(float(s.quantile(0.75)), 0) if len(s) else None}


def salary_tables(df: pd.DataFrame, min_group: int = 30) -> dict[str, pd.DataFrame]:
    rows = []
    for role, g in df.groupby("role_family_rule"):
        st = _stats(g["salary"])
        rows.append({"role_family": role, "job_n": len(g), "salary_coverage": round(len(g[g["salary"].notna()]) / len(g), 3) if len(g) else 0, **st})
    by_role = pd.DataFrame(rows).sort_values("salary_n", ascending=False)

    d = df[df["city_clean"] != ""]
    rows = []
    for city, g in d.groupby("city_clean"):
        if len(g) < 5:
            continue
        st = _stats(g["salary"])
        rows.append({"city": city, "job_n": len(g), "salary_coverage": round(len(g[g["salary"].notna()]) / len(g), 3), **st})
    by_city = pd.DataFrame(rows).sort_values(["salary_n", "job_n"], ascending=False).head(25) if rows else pd.DataFrame()

    # 经验区间
    exp = pd.to_numeric(df.get("min_experience_years"), errors="coerce")
    bins = [-1, 1, 3, 5, 9, 100]
    labels = ["0-1年", "2-3年", "4-5年", "6-9年", "10年+"]
    exp_bin = pd.cut(exp, bins=bins, labels=labels)
    rows = []
    for label, g in df.groupby(exp_bin, observed=True):
        if len(g) < 10:
            continue
        st = _stats(g["salary"])
        rows.append({"experience_bin": str(label), "job_n": len(g), "salary_coverage": round(len(g[g["salary"].notna()]) / len(g), 3), **st})
    by_exp = pd.DataFrame(rows)

    # 技能薪资溢价（同一岗位族内：要求技能 S vs 不要求的薪资差，两组各 >= min_group 条有薪资记录）
    X = skill_matrix(df)
    prem_rows = []
    if X.shape[1]:
        for role, g in df.groupby("role_family_rule"):
            g = g[g["salary"].notna()]
            if len(g) < 2 * min_group:
                continue
            Xg = X.loc[g.index]
            sal = g["salary"].to_numpy()
            for skill in Xg.columns:
                mask = Xg[skill].to_numpy().astype(bool)
                n_yes, n_no = int(mask.sum()), int((~mask).sum())
                if n_yes < min_group or n_no < min_group:
                    continue
                med_yes, med_no = float(np.median(sal[mask])), float(np.median(sal[~mask]))
                prem_rows.append({"role_family": role, "skill": skill, "n_yes": n_yes, "n_no": n_no,
                                  "median_yes": round(med_yes), "median_no": round(med_no),
                                  "premium": round(med_yes - med_no), "premium_pct": round((med_yes - med_no) / med_no * 100, 1) if med_no else None})
    premium = pd.DataFrame(prem_rows).sort_values("premium_pct", ascending=False) if prem_rows else pd.DataFrame()
    return {"salary_by_role": by_role, "salary_by_city": by_city, "salary_by_experience": by_exp, "skill_premium": premium}
