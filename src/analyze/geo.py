"""城市分析：岗位数、薪资、城市技能 Top。"""
import pandas as pd

from .common import skill_matrix


def city_tables(df: pd.DataFrame, top_cities: int = 15, top_skills: int = 10) -> dict[str, pd.DataFrame]:
    d = df[df["city_clean"] != ""].copy()
    if not len(d):
        return {"city_summary": pd.DataFrame(), "city_top_skills": pd.DataFrame()}
    rows = []
    for city, g in d.groupby("city_clean"):
        s = g["salary"].dropna()
        rows.append({"city": city, "job_n": len(g), "salary_n": int(s.count()),
                     "salary_coverage": round(len(s) / len(g), 3),
                     "median_salary": round(float(s.median())) if len(s) >= 5 else None})
    summary = pd.DataFrame(rows).sort_values("job_n", ascending=False).head(30)

    X = skill_matrix(d)
    top_names = summary["city"].head(top_cities).tolist()
    skill_rows = []
    for city in top_names:
        g = d[d["city_clean"] == city]
        Xc = X.loc[g.index]
        share = Xc.mean(axis=0).sort_values(ascending=False).head(top_skills)
        for rank, (skill, v) in enumerate(share.items(), 1):
            if v <= 0:
                continue
            skill_rows.append({"city": city, "rank": rank, "skill": skill, "share": round(float(v), 4), "jd_count": int(Xc[skill].sum())})
    return {"city_summary": summary, "city_top_skills": pd.DataFrame(skill_rows)}
