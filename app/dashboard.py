"""Streamlit 看板 + 个性化查询页。

启动：
    streamlit run app/dashboard.py
页面：概览、技能需求、技能组合、薪资、城市、抽取质量与成本、个性化查询（含 RAG 建议）
"""
import json
import os
import sys

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app.personalize import compute_stats, filter_jobs, retrieve_similar, run_query  # noqa: E402
from src.analyze.common import load_extracted, skill_matrix  # noqa: E402
from src.analyze.cooccur import cooccurrence_tables  # noqa: E402
from src.analyze.salary import salary_tables  # noqa: E402
from src.common import abspath, load_config  # noqa: E402
from src.extract.skills_dict import SKILL_NAMES  # noqa: E402
from src.rag.generate import generate_advice  # noqa: E402

st.set_page_config(page_title="招聘 JD 技能分析", layout="wide")
CFG = load_config()
OUT_DIR = abspath(CFG["paths"]["outputs"])
PAGES = ["概览", "技能需求", "技能组合", "薪资", "城市", "抽取质量与成本", "个性化查询"]


@st.cache_data(show_spinner=False)
def load_df(path: str) -> pd.DataFrame:
    return load_extracted(CFG, path)


@st.cache_data(show_spinner=False)
def read_csv_if_exists(path: str) -> pd.DataFrame | None:
    return pd.read_csv(path, encoding="utf-8-sig") if os.path.exists(path) else None


def apply_filters(d: pd.DataFrame, roles: list, cities: list, remote: str, exp: str) -> pd.DataFrame:
    if roles:
        d = d[d["role_family_rule"].isin(roles)]
    if cities:
        d = d[d["city_clean"].isin(cities)]
    if remote != "全部":
        d = d[d["remote"].fillna("未提及").astype(str) == remote]
    if exp != "全部":
        e = pd.to_numeric(d["min_experience_years"], errors="coerce")
        if exp == "不限/未写":
            d = d[e.isna()]
        elif exp == "0-1年":
            d = d[e <= 1]
        elif exp == "2-3年":
            d = d[(e >= 2) & (e <= 3)]
        elif exp == "4-5年":
            d = d[(e >= 4) & (e <= 5)]
        elif exp == "6-9年":
            d = d[(e >= 6) & (e <= 9)]
        elif exp == "10年+":
            d = d[e >= 10]
    return d


# ---------------- 页面 ----------------
def page_overview(df: pd.DataFrame):
    st.title("概览")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("抽取岗位数", f"{len(df):,}")
    c2.metric("抽取成功率", f"{df['ok'].mean() * 100:.1f}%" if "ok" in df else "-")
    c3.metric("平均技能数/条", f"{df['n_skills'].mean():.2f}" if "n_skills" in df else "-")
    c4.metric("薪资覆盖率", f"{df['salary'].notna().mean() * 100:.1f}%")
    c5.metric("远程标记覆盖率", f"{df['remote'].notna().mean() * 100:.1f}%" if "remote" in df else "-")

    st.subheader("岗位族分布（标题规则映射）")
    vc = df["role_family_rule"].value_counts().reset_index()
    vc.columns = ["岗位族", "岗位数"]
    st.plotly_chart(px.bar(vc, x="岗位族", y="岗位数", text="岗位数"), use_container_width=True)

    with st.expander("数据清洗 / 抽样 / 去重审计"):
        for name, label in (("cleaning_audit.csv", "清洗审计"), ("sampling_summary.csv", "抽样汇总"), ("dedupe_audit.csv", "去重审计")):
            t = read_csv_if_exists(os.path.join(OUT_DIR, name))
            if t is not None:
                st.markdown(f"**{label}**")
                st.dataframe(t, use_container_width=True, hide_index=True)


def page_skills(df: pd.DataFrame):
    st.title("技能需求")
    st.caption(f"当前筛选岗位数：{len(df):,}")
    if len(df) == 0:
        st.warning("当前筛选没有岗位")
        return
    X = skill_matrix(df)
    share = X.mean(axis=0).sort_values(ascending=False)
    top = share.head(20).reset_index()
    top.columns = ["技能", "岗位占比"]
    top["岗位占比"] = (top["岗位占比"] * 100).round(1)
    st.subheader("技能需求 Top 20")
    st.plotly_chart(px.bar(top.iloc[::-1], x="岗位占比", y="技能", orientation="h", text="岗位占比"), use_container_width=True)

    st.subheader("技能 × 岗位族 渗透率热力图")
    skills = share.head(15).index.tolist()
    roles = [r for r, g in df.groupby("role_family_rule") if len(g) >= 30]
    if roles and skills:
        mat = []
        for role in roles:
            g = df[df["role_family_rule"] == role]
            mat.append((X.loc[g.index, skills].mean(axis=0).values * 100).round(1))
        fig = px.imshow(pd.DataFrame(mat, index=roles, columns=skills), aspect="auto", text_auto=".0f",
                        color_continuous_scale="YlOrRd", labels={"color": "占比 %"})
        fig.update_layout(height=max(420, 120 + 44 * len(roles)))
        st.plotly_chart(fig, use_container_width=True)
    st.dataframe(top, use_container_width=True, hide_index=True)


def page_cooccur(df: pd.DataFrame):
    st.title("技能组合")
    st.caption(f"当前筛选岗位数：{len(df):,}")
    if len(df) < 30:
        st.warning("样本太少（<30），组合统计不稳定，请放宽筛选")
        return
    with st.spinner("计算技能共现…"):
        t = cooccurrence_tables(df, min_support=0.01, top_pairs=60, top_triples=30)
    pairs, triples = t["skill_pairs"], t["skill_triples"]
    if pairs is not None and len(pairs):
        st.subheader("技能对（按 lift 排序 Top 30）")
        p = pairs.sort_values("lift", ascending=False).head(30).copy()
        p["support_pct"] = (p["support"] * 100).round(1)
        st.dataframe(p[["skill_a", "skill_b", "support_pct", "lift", "jd_count"]], use_container_width=True, hide_index=True)
        st.caption("support = 两个技能同时出现在同一岗位的比例；lift = 实际共现 / 独立假设下的期望共现（>1 说明常一起出现）")
    if triples is not None and len(triples):
        st.subheader("技能三元组 Top 15（按支持度）")
        tt = triples.head(15).copy()
        tt["support_pct"] = (tt["support"] * 100).round(1)
        st.dataframe(tt[["skill_a", "skill_b", "skill_c", "support_pct", "lift", "jd_count"]], use_container_width=True, hide_index=True)
    net = os.path.join(OUT_DIR, "figures", "fig_cooccur_network.html")
    if os.path.exists(net):
        import streamlit.components.v1 as components
        st.subheader("技能共现网络")
        components.html(open(net, encoding="utf-8").read(), height=640, scrolling=True)


def page_salary(df: pd.DataFrame):
    st.title("薪资")
    d = df[df["salary"].notna() & (df["salary"] > 1000)]
    st.caption(f"当前筛选岗位 {len(df):,} 条，其中有公开薪资（normalized_salary）{len(d):,} 条，覆盖率 {len(d) / max(len(df), 1) * 100:.1f}%")
    if len(d) == 0:
        st.warning("当前筛选下没有薪资样本")
        return
    st.subheader("薪资分布（按岗位族）")
    order = d.groupby("role_family_rule")["salary"].median().sort_values(ascending=False).index.tolist()
    fig = px.box(d, x="role_family_rule", y="salary", color="role_family_rule", category_orders={"role_family_rule": order})
    fig.update_layout(showlegend=False, xaxis_title="岗位族", yaxis_title="年薪（USD）")
    st.plotly_chart(fig, use_container_width=True)

    st.subheader("城市薪资中位数（有薪资样本 ≥ 20）")
    g = d[d["city_clean"] != ""].groupby("city_clean")["salary"].agg(["count", "median"]).reset_index()
    g = g[g["count"] >= 20].sort_values("median", ascending=False).head(12)
    if len(g):
        st.plotly_chart(px.bar(g, x="city_clean", y="median", text=g["median"].round(0).astype(int), hover_data=["count"]), use_container_width=True)

    st.subheader("技能薪资溢价（同一岗位族内，两组各 ≥ 30）")
    with st.spinner("计算技能溢价…"):
        prem = salary_tables(df.drop(columns=["salary"], errors="ignore").assign(salary=df["salary"]), min_group=30)["skill_premium"]
    if prem is not None and len(prem):
        show = prem.head(30).copy()
        show["premium_pct"] = show["premium_pct"].astype(str) + "%"
        st.dataframe(show[["role_family", "skill", "n_yes", "n_no", "median_yes", "median_no", "premium", "premium_pct"]],
                     use_container_width=True, hide_index=True)
    else:
        st.info("该筛选下没有同时满足两组各 ≥30 条的技能-岗位族组合")


def page_city(df: pd.DataFrame):
    st.title("城市")
    d = df[df["city_clean"] != ""]
    st.caption(f"有城市信息的岗位 {len(d):,} 条")
    if len(d) == 0:
        st.warning("当前筛选没有带城市信息的岗位")
        return
    g = d.groupby("city_clean").agg(job_n=("job_id", "count"), salary_n=("salary", lambda s: int(s.notna().sum())),
                                    median_salary=("salary", "median")).reset_index()
    g = g.sort_values("job_n", ascending=False).head(20)
    st.subheader("岗位数 Top 20 城市")
    st.plotly_chart(px.bar(g, x="city_clean", y="job_n", text="job_n"), use_container_width=True)

    cities = g["city_clean"].tolist()
    city = st.selectbox("选择城市查看详情", cities)
    if city:
        cg = d[d["city_clean"] == city]
        c1, c2, c3 = st.columns(3)
        c1.metric("岗位数", f"{len(cg):,}")
        sal = cg["salary"].dropna()
        c2.metric("薪资中位数", f"${int(sal.median()):,}" if len(sal) >= 5 else "样本不足")
        c3.metric("薪资样本", f"{len(sal):,}（覆盖 {len(sal) / max(len(cg), 1) * 100:.0f}%）")
        Xc = skill_matrix(cg)
        if Xc.shape[1]:
            s = Xc.mean(axis=0).sort_values(ascending=False).head(15).reset_index()
            s.columns = ["技能", "占比"]
            s["占比"] = (s["占比"] * 100).round(1)
            st.plotly_chart(px.bar(s.iloc[::-1], x="占比", y="技能", orientation="h", text="占比"), use_container_width=True)


def page_quality(df: pd.DataFrame):
    st.title("抽取质量与成本")
    report = os.path.abspath(os.path.join(ROOT, "outputs", "evaluation_report.md"))
    if os.path.exists(report):
        st.markdown(open(report, encoding="utf-8").read())
    else:
        st.info("评测报告尚未生成（运行 `python scripts/run_eval.py --report`）")
    st.subheader("抽取耗时与 Token")
    c1, c2, c3, c4 = st.columns(4)
    lat = df["latency_ms"].astype(float) / 1000 if "latency_ms" in df else pd.Series(dtype=float)
    c1.metric("平均延迟/条", f"{lat.mean():.2f}s" if len(lat) else "-")
    c2.metric("平均 prompt tokens", f"{df['prompt_tokens'].mean():.0f}" if "prompt_tokens" in df else "-")
    c3.metric("平均 completion tokens", f"{df['completion_tokens'].mean():.0f}" if "completion_tokens" in df else "-")
    c4.metric("JSON 成功率", f"{df['ok'].mean() * 100:.1f}%" if "ok" in df else "-")
    if len(lat):
        fig = px.histogram(lat.clip(upper=lat.quantile(0.99)), nbins=40, labels={"value": "单条延迟（秒）", "count": "岗位数"})
        fig.update_layout(showlegend=False, title="抽取延迟分布")
        st.plotly_chart(fig, use_container_width=True)


def page_personalize(df: pd.DataFrame):
    st.title("个性化查询")
    st.caption("输入你的条件 → 市场技能需求、薪资参考、差距清单与相似真实 JD；可再让本地 0.8B 模型基于检索到的 JD 生成一段建议（RAG）")
    top_cities = df["city_clean"].replace("", pd.NA).dropna().value_counts().head(30).index.tolist()
    with st.form("profile_form"):
        c1, c2, c3 = st.columns(3)
        role = c1.selectbox("目标岗位族（必填）", sorted(df["role_family_rule"].dropna().unique().tolist()))
        city = c2.selectbox("目标城市（可选）", ["不限"] + top_cities)
        education = c3.selectbox("学历（可选）", ["不限", "high_school", "associate", "bachelor", "master", "phd"])
        c4, c5 = st.columns([1, 2])
        no_year_limit = c4.checkbox("不限工作年限", value=False)
        years = c5.slider("工作年限（年）", 0, 15, 1, disabled=no_year_limit)
        user_skills = st.multiselect("已有技能（可多选）", sorted(SKILL_NAMES), default=["Python", "SQL", "Excel"])
        submitted = st.form_submit_button("查询", use_container_width=True)

    if submitted:
        profile = {
            "role_family": role, "city": None if city == "不限" else city,
            "education": None if education == "不限" else education,
            "years": None if no_year_limit else int(years), "user_skills": user_skills,
        }
        with st.spinner("查询中…"):
            res = run_query(df, CFG, **profile, with_advice=False)
        st.session_state["query"] = {"profile": profile, "result": res}
        st.session_state.pop("advice", None)

    q = st.session_state.get("query")
    if not q:
        st.info("填写条件后点击「查询」")
        return
    profile, res = q["profile"], q["result"]
    stats, similar = res["stats"], res["similar_jds"]
    st.markdown("---")
    c1, c2 = st.columns(2)
    c1.metric("匹配岗位数", f"{res['n_jobs']:,}")
    sal = stats["salary"]
    c2.metric("薪资中位数", f"${int(sal['median']):,}" if sal["median"] is not None else "样本不足")
    for note in res["relax_notes"]:
        st.warning(note)
    if res["n_jobs"] == 0:
        st.error("没有匹配的岗位，请调整条件")
        return

    left, right = st.columns([1.1, 1])
    with left:
        st.subheader("1. 需要掌握的技能 Top 10")
        t = pd.DataFrame(stats["top_skills"])
        if len(t):
            t["share_pct"] = (t["share"] * 100).round(1)
            st.plotly_chart(px.bar(t.iloc[::-1], x="share_pct", y="skill", orientation="h", text="share_pct"), use_container_width=True)
        st.subheader("2. 常见技能组合")
        cb = pd.DataFrame(stats["combos"])
        if len(cb):
            cb["support_pct"] = (cb["support"] * 100).round(1)
            st.dataframe(cb[["skill_a", "skill_b", "support_pct", "jd_count"]], use_container_width=True, hide_index=True)
        else:
            st.caption("样本较少，未发现明显的技能组合")
    with right:
        st.subheader("3. 薪资参考")
        if sal["median"] is not None:
            st.write(f"中位数 **${int(sal['median']):,}** ｜ P25 ${int(sal['p25']):,} ｜ P75 ${int(sal['p75']):,}")
            st.caption(f"基于 {sal['salary_n']} 条有薪资岗位（覆盖率 {sal['coverage'] * 100:.1f}%）")
        else:
            st.write("该条件下无足够薪资样本")
        st.subheader("4. 你的技能差距清单")
        gap = stats["gap"]
        if gap:
            st.write("、".join([f"**{g['skill']}**（{g['share'] * 100:.0f}%）" for g in gap[:8]]))
            st.caption("按市场需求排序；百分比为要求该技能的岗位占比")
        else:
            st.success("你的已有技能已覆盖全部 Top 10 高频技能")
        st.subheader("5. 相似真实岗位")
        if similar:
            sd = pd.DataFrame([{
                "标题": s["title"], "公司": s["company"], "城市": s["city"],
                "相似度": s["similarity"], "技能": ", ".join(s["skills"][:6]),
            } for s in similar])
            st.dataframe(sd, use_container_width=True, hide_index=True)
        else:
            st.caption("未检索到相似岗位（请确认向量库已构建）")

    st.markdown("---")
    st.subheader("6. 个性化建议（RAG）")
    st.caption(f"由本地小模型 Qwen3.5-0.8B 基于上述统计与检索到的 {len(similar)} 条相似 JD 生成，仅供参考")
    if st.button("生成个性化建议（RAG，约 3–5 秒）"):
        with st.spinner("0.8B 模型生成中…"):
            adv = generate_advice(profile, stats, similar, CFG)
        st.session_state["advice"] = adv
    adv = st.session_state.get("advice")
    if adv:
        st.write(adv.get("advice", ""))
        if adv.get("focus_skills"):
            st.caption("重点补强：" + "、".join(adv["focus_skills"]))
        if adv.get("cited"):
            st.caption("引用依据：" + "；".join(
                f"[J{i}] {s['title']}" for i, s in enumerate(similar[:5], 1) if f"J{i}" in adv["cited"]))
        if adv.get("source") == "rag":
            st.success(f"本地 0.8B 生成成功（{adv.get('latency_s', 0):.1f}s，基于 {len(similar)} 条相似 JD）")
        else:
            st.info(f"当前显示模板生成版本（模型未启用或校验未通过：{'; '.join(adv.get('errors') or [])[:120]}）")


def main():
    path = os.path.join(abspath(CFG["paths"]["processed"]), "jobs_extracted.parquet")
    if not os.path.exists(path):
        st.error(f"缺少抽取结果 {path}，请先运行流水线 `python scripts/run_pipeline.py --stage extract`")
        return
    df = load_df(path)

    st.sidebar.title("招聘 JD 技能分析")
    page = st.sidebar.radio("页面", PAGES)
    st.sidebar.caption(f"数据：{len(df):,} 条抽取结果")

    if page in ("技能需求", "技能组合", "薪资", "城市"):
        with st.sidebar.expander("筛选器", expanded=True):
            roles = st.multiselect("岗位族", sorted(df["role_family_rule"].dropna().unique().tolist()))
            cities = st.multiselect("城市（Top30）", df["city_clean"].replace("", pd.NA).dropna().value_counts().head(30).index.tolist())
            remote = st.selectbox("办公形式", ["全部", "remote", "hybrid", "onsite", "未提及"])
            exp = st.selectbox("经验要求", ["全部", "不限/未写", "0-1年", "2-3年", "4-5年", "6-9年", "10年+"])
        d = apply_filters(df, roles, cities, remote, exp)
    else:
        d = df

    if page == "概览":
        page_overview(df)
    elif page == "技能需求":
        page_skills(d)
    elif page == "技能组合":
        page_cooccur(d)
    elif page == "薪资":
        page_salary(d)
    elif page == "城市":
        page_city(d)
    elif page == "抽取质量与成本":
        page_quality(df)
    elif page == "个性化查询":
        page_personalize(df)


if __name__ == "__main__":
    main()
