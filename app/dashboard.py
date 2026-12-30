"""Streamlit 看板 + 个性化查询页（美化版）。

启动：
    .venv\\Scripts\\python.exe -m streamlit run app/dashboard.py
导航：🎯 个性化查询（默认首页/核心功能）→ 概览、技能需求、技能组合、薪资分析、城市洞察、抽取质量与成本
"""
import os
import sys

import pandas as pd
import plotly.express as px
import streamlit as st

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app.personalize import run_query  # noqa: E402
from src.analyze.common import load_extracted, skill_matrix  # noqa: E402
from src.analyze.cooccur import cooccurrence_tables  # noqa: E402
from src.analyze.salary import salary_tables  # noqa: E402
from src.common import abspath, load_config  # noqa: E402
from src.extract.skills_dict import SKILL_NAMES  # noqa: E402
from src.rag.generate import generate_advice  # noqa: E402

st.set_page_config(page_title="招聘 JD 技能分析", page_icon="📊", layout="wide", initial_sidebar_state="expanded")
CFG = load_config()
OUT_DIR = abspath(CFG["paths"]["outputs"])

# ---------------- 样式 ----------------
CSS = """
<style>
.block-container { padding-top: 1.3rem; padding-bottom: 3rem; max-width: 1280px; }
section[data-testid="stSidebar"] { background: linear-gradient(180deg, #0f172a 0%, #1e293b 100%); }
section[data-testid="stSidebar"] * { color: #e2e8f0 !important; }
section[data-testid="stSidebar"] .stRadio label { padding: 7px 10px; border-radius: 10px; margin-bottom: 2px; }
section[data-testid="stSidebar"] .stRadio label:has(input:checked) { background: rgba(59,130,246,.28); font-weight: 700; }
section[data-testid="stSidebar"] .stRadio label:hover { background: rgba(148,163,184,.16); }
.brand { font-size: 20px; font-weight: 800; letter-spacing: .3px; margin-bottom: 2px; }
.hero { background: linear-gradient(135deg, #1d4ed8 0%, #4f46e5 55%, #7c3aed 100%); color: #fff;
        padding: 26px 30px; border-radius: 18px; margin-bottom: 18px; box-shadow: 0 8px 24px rgba(37,99,235,.18); }
.hero h1 { color: #fff !important; font-size: 28px; margin: 0 0 6px 0; font-weight: 800; }
.hero p { color: #e0e7ff; margin: 0; font-size: 15px; line-height: 1.6; }
.hero-badge { display: inline-block; background: rgba(255,255,255,.18); color: #fff; border-radius: 999px;
              padding: 2px 12px; font-size: 12px; margin-bottom: 10px; letter-spacing: .5px; }
.hero-small { padding: 18px 24px; border-radius: 14px; }
.hero-small h1 { font-size: 22px; }
.note { background: #eff6ff; border-left: 4px solid #3b82f6; border-radius: 8px; padding: 10px 14px;
        color: #1e3a8a; font-size: 13.5px; line-height: 1.7; margin-bottom: 14px; }
.note-warn { background: #fffbeb; border-left-color: #f59e0b; color: #78350f; }
.chip { display: inline-block; background: #eef2ff; color: #3730a3; border: 1px solid #c7d2fe;
        border-radius: 999px; padding: 3px 12px; margin: 3px 6px 3px 0; font-size: 13px; }
.chip-gap { background: #fef2f2; color: #b91c1c; border-color: #fecaca; }
.chip-ok { background: #ecfdf5; color: #047857; border-color: #a7f3d0; }
.advice-box { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 12px; padding: 16px 20px;
              font-size: 15px; line-height: 1.9; color: #0f172a; white-space: pre-wrap; }
.badge-rag { display: inline-block; background: #dcfce7; color: #166534; border-radius: 999px;
             padding: 2px 10px; font-size: 12px; margin-right: 8px; }
.badge-tpl { display: inline-block; background: #fef3c7; color: #92400e; border-radius: 999px;
             padding: 2px 10px; font-size: 12px; margin-right: 8px; }
.section-title { font-size: 17px; font-weight: 800; color: #0f172a; margin: 4px 0 8px 0; }
.small-note { color: #64748b; font-size: 12.5px; font-weight: 400; }
[data-testid="stMetricValue"] { font-size: 26px; font-weight: 800; color: #1e3a8a; }
div[data-testid="stVerticalBlockBorderWrapper"] { border-radius: 14px; }
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

NAV = [
    ("🎯 个性化查询", "personalize"),
    ("📋 概览", "overview"),
    ("🧠 技能需求", "skills"),
    ("🔗 技能组合", "cooccur"),
    ("💰 薪资分析", "salary"),
    ("📍 城市洞察", "city"),
    ("✅ 抽取质量与成本", "quality"),
]


@st.cache_data(show_spinner=False)
def load_df(path: str) -> pd.DataFrame:
    return load_extracted(CFG, path)


@st.cache_data(show_spinner=False)
def read_csv_if_exists(path: str) -> pd.DataFrame | None:
    return pd.read_csv(path, encoding="utf-8-sig") if os.path.exists(path) else None


def hero(title: str, subtitle: str, badge: str = "", small: bool = False):
    cls = "hero hero-small" if small else "hero"
    badge_html = f'<div class="hero-badge">{badge}</div>' if badge else ""
    st.markdown(f'<div class="{cls}">{badge_html}<h1>{title}</h1><p>{subtitle}</p></div>', unsafe_allow_html=True)


def note(title: str, body: str, warn: bool = False):
    cls = "note note-warn" if warn else "note"
    st.markdown(f'<div class="{cls}"><b>{title}</b>　{body}</div>', unsafe_allow_html=True)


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


def _reset_filters():
    for k in ["f_roles", "f_cities", "f_remote", "f_exp"]:
        st.session_state.pop(k, None)


def filter_panel(df: pd.DataFrame) -> pd.DataFrame:
    """筛选器放在页面顶部（卡片内），带重置按钮与结果计数。"""
    city_opts = df["city_clean"].replace("", pd.NA).dropna().value_counts().head(30).index.tolist()
    role_opts = sorted(df["role_family_rule"].dropna().unique().tolist())
    with st.container(border=True):
        st.markdown('<div class="section-title">🔎 筛选条件 <span class="small-note">不选 = 全部；改动后本页所有图表实时联动</span></div>', unsafe_allow_html=True)
        c1, c2, c3, c4 = st.columns([1.7, 1.7, 1.0, 1.1])
        roles = c1.multiselect("岗位族", role_opts, key="f_roles", placeholder="不选 = 全部岗位族")
        cities = c2.multiselect("城市（Top 30）", city_opts, key="f_cities", placeholder="不选 = 全部城市")
        remote = c3.selectbox("办公形式", ["全部", "remote", "hybrid", "onsite", "未提及"], key="f_remote")
        exp = c4.selectbox("经验要求", ["全部", "不限/未写", "0-1年", "2-3年", "4-5年", "6-9年", "10年+"], key="f_exp")
        d = apply_filters(df, roles, cities, remote, exp)
        left, right = st.columns([6, 1])
        left.caption(f"当前筛选：**{len(d):,}** / {len(df):,} 个岗位（{len(d) / max(len(df), 1) * 100:.1f}%）")
        right.button("重置筛选", key="reset_filters_btn", on_click=_reset_filters, width="stretch")
    return d


def chips(items: list[str], cls: str = "chip") -> str:
    return "".join(f'<span class="{cls}">{x}</span>' for x in items)


# ---------------- 个性化查询（核心功能，首页） ----------------
def page_personalize(df: pd.DataFrame):
    hero("🎯 个性化求职技能分析",
         "输入目标岗位与现有技能 → 市场要求什么 · 你还缺什么 · 薪资参考 · 相似真实岗位 · 本地 0.8B 模型基于检索 JD 生成建议（RAG）",
         badge="核心功能 · CORE FEATURE")
    note("怎么用",
         "填写下方条件并点击「开始分析」，先得到 4 类确定性结果（技能需求、薪资参考、差距清单、相似真实 JD）；再点「生成个性化建议（RAG）」，由本地 Qwen3.5-0.8B 基于统计与检索到的 JD 写一段中文建议。")

    top_cities = df["city_clean"].replace("", pd.NA).dropna().value_counts().head(30).index.tolist()
    role_opts = sorted(df["role_family_rule"].dropna().unique().tolist())
    with st.container(border=True):
        st.markdown('<div class="section-title">① 填写你的条件</div>', unsafe_allow_html=True)
        with st.form("profile_form"):
            c1, c2, c3 = st.columns(3)
            role = c1.selectbox("目标岗位族（必填）", role_opts, index=role_opts.index("Data Analytics / BI") if "Data Analytics / BI" in role_opts else 0)
            city = c2.selectbox("目标城市（可选）", ["不限"] + top_cities, index=1 if "New York" in top_cities else 0)
            education = c3.selectbox("学历（可选）", ["不限", "high_school", "associate", "bachelor", "master", "phd"], index=3)
            c4, c5 = st.columns([1, 2.4])
            no_year_limit = c4.checkbox("不限工作年限", value=False)
            years = c5.slider("工作年限（年）", 0, 15, 1, disabled=no_year_limit, help="用于筛选要求年限 ≤ 你的年限的岗位；不勾选时按所选年限筛选")
            user_skills = st.multiselect("已有技能（可多选）", sorted(SKILL_NAMES), default=["Python", "SQL", "Excel"],
                                         help="从 154 个规范技能词典中选择你已掌握的技能；不选也可以")
            submitted = st.form_submit_button("🔍 开始分析", type="primary", width="stretch")
        st.caption("示例：岗位族 Data Analytics / BI · 城市 New York · 学历 bachelor · 工作年限 1 年 · 已有技能 Python / SQL / Excel")

    if submitted:
        profile = {
            "role_family": role, "city": None if city == "不限" else city,
            "education": None if education == "不限" else education,
            "years": None if no_year_limit else int(years), "user_skills": user_skills,
        }
        with st.spinner("正在筛选并计算…"):
            res = run_query(df, CFG, **profile, with_advice=False)
        st.session_state["query"] = {"profile": profile, "result": res}
        st.session_state.pop("advice", None)

    q = st.session_state.get("query")
    if not q:
        with st.container(border=True):
            st.markdown('<div class="section-title">你将得到什么</div>', unsafe_allow_html=True)
            a, b, c, d = st.columns(4)
            a.markdown("**🧠 技能需求**\n\n目标条件下最常要求的技能 Top 10 与常见组合")
            b.markdown("**💰 薪资参考**\n\n市场薪资中位数与四分位区间（含样本量与覆盖率）")
            c.markdown("**🎯 差距清单**\n\n按市场需求排序的你还需要补的技能")
            d.markdown("**🤖 RAG 建议**\n\n0.8B 模型基于检索到的真实 JD 生成一段中文建议")
        return

    profile, res = q["profile"], q["result"]
    stats, similar = res["stats"], res["similar_jds"]
    sal = stats["salary"]
    st.markdown("---")
    with st.container(border=True):
        st.markdown('<div class="section-title">② 结果概览</div>', unsafe_allow_html=True)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("匹配岗位数", f"{res['n_jobs']:,}", help="在 9,651 条抽取结果中满足你全部条件的岗位数；少于 30 条时会自动逐级放宽条件并在下方提示")
        m2.metric("薪资中位数", f"${int(sal['median']):,}" if sal["median"] is not None else "样本不足",
                  help="仅统计数据集中带公开薪资字段（normalized_salary，年薪，已剔除异常值）的岗位")
        m3.metric("薪资覆盖率", f"{sal['coverage'] * 100:.1f}%", help="有公开薪资的岗位数 ÷ 匹配岗位数；比例不高时薪资仅供参考")
        m4.metric("相似岗位数", f"{len(similar)}", help="用向量数据库（bge-small + Chroma）按你的画像检索到的真实 JD 数（Top-5）")
        for n in res["relax_notes"]:
            st.warning(f"⚠️ {n}")

    if res["n_jobs"] == 0:
        st.error("没有匹配的岗位，请调整条件后重试")
        return

    left, right = st.columns([1.25, 1])
    with left:
        with st.container(border=True):
            st.markdown('<div class="section-title">🧠 你需要掌握的技能 Top 10</div>', unsafe_allow_html=True)
            t = pd.DataFrame(stats["top_skills"])
            if len(t):
                t["岗位占比 %"] = (t["share"] * 100).round(1)
                fig = px.bar(t.iloc[::-1], x="岗位占比 %", y="skill", orientation="h", text="岗位占比 %",
                             color="岗位占比 %", color_continuous_scale="Blues", labels={"skill": ""})
                fig.update_layout(height=380, coloraxis_showscale=False, margin=dict(l=4, r=10, t=6, b=6))
                st.plotly_chart(fig, width="stretch")
                st.caption("岗位占比 = 要求该技能的岗位数 ÷ 当前匹配岗位数；占比越高说明在该条件下越通用。")
            else:
                st.info("样本中未抽取到技能")
    with right:
        with st.container(border=True):
            st.markdown('<div class="section-title">🎯 你的技能差距清单</div>', unsafe_allow_html=True)
            gap = stats["gap"]
            if gap:
                st.markdown(chips([f"{g['skill']}（{g['share'] * 100:.0f}%）" for g in gap[:10]], "chip chip-gap"), unsafe_allow_html=True)
                st.caption("只列出高频技能中你尚未掌握的，按岗位占比从高到低排序；括号内为要求该技能的岗位占比。")
                st.markdown(f"**建议优先补：** {gap[0]['skill']}" + (f" → {gap[1]['skill']}" if len(gap) > 1 else ""))
            else:
                st.markdown(chips(["已覆盖全部 Top 10 高频技能"], "chip chip-ok"), unsafe_allow_html=True)
                st.caption("你的已有技能已覆盖该条件下全部 Top 10 高频技能，可继续用项目经验巩固。")
        with st.container(border=True):
            st.markdown('<div class="section-title">💰 薪资参考</div>', unsafe_allow_html=True)
            if sal["median"] is not None:
                s1, s2, s3 = st.columns(3)
                s1.metric("中位数", f"${int(sal['median']):,}")
                s2.metric("P25", f"${int(sal['p25']):,}")
                s3.metric("P75", f"${int(sal['p75']):,}")
                st.progress(min(sal["coverage"], 1.0), text=f"有薪资样本 {sal['salary_n']} 条，覆盖率 {sal['coverage'] * 100:.1f}%")
                st.caption("P25–P75 是中间 50% 岗位的薪资区间；覆盖率较低时数字仅作方向参考。")
            else:
                st.info("该条件下没有足够的公开薪资样本")

    with st.container(border=True):
        st.markdown('<div class="section-title">🔗 常见技能组合</div>', unsafe_allow_html=True)
        cb = pd.DataFrame(stats["combos"])
        if len(cb):
            cb["同时出现比例 %"] = (cb["support"] * 100).round(1)
            cb = cb.rename(columns={"skill_a": "技能 A", "skill_b": "技能 B", "jd_count": "岗位数"})
            st.dataframe(cb[["技能 A", "技能 B", "同时出现比例 %", "岗位数"]], width="stretch", hide_index=True)
            st.caption("同时出现比例 = 两技能在同一岗位同时被要求的比例；可作为学习组合参考（如先 SQL + Python + Tableau）。")
        else:
            st.caption("样本较少，未发现明显的技能组合（要求同时出现比例 ≥ 5%）")

    with st.container(border=True):
        st.markdown('<div class="section-title">📍 相似真实岗位（向量检索 Top-5）</div>', unsafe_allow_html=True)
        if similar:
            sd = pd.DataFrame([{
                "相似度": s["similarity"], "职位": s["title"], "公司": s["company"], "城市": s["city"],
                "要求技能": ", ".join(s["skills"][:8]) or "-",
            } for s in similar])
            st.dataframe(sd, width="stretch", hide_index=True, column_config={
                "相似度": st.column_config.ProgressColumn("相似度", min_value=0.0, max_value=1.0, format="%.2f"),
            })
            st.caption("由 bge-small-en-v1.5 向量 + Chroma 从 1 万条 JD 中按余弦相似度检索得到；相似度越高越接近你的画像。")
        else:
            st.caption("未检索到相似岗位（请确认向量库已构建）")

    with st.container(border=True):
        st.markdown('<div class="section-title">🤖 AI 个性化建议（RAG）</div>', unsafe_allow_html=True)
        st.markdown(f'<span class="small-note">由本地 Qwen3.5-0.8B 仅基于上面的统计结果与 {len(similar)} 条相似 JD 生成，不联网、不编造材料外信息；'
                    f'生成后会做技能/薪资/引用校验，不通过自动回退模板。</span>', unsafe_allow_html=True)
        if st.button("✨ 生成个性化建议（RAG，约 3–5 秒）", type="primary", key="rag_btn"):
            with st.spinner("本地 0.8B 模型生成中…"):
                adv = generate_advice(profile, stats, similar, CFG)
            st.session_state["advice"] = adv
        adv = st.session_state.get("advice")
        if adv:
            if adv.get("source") == "rag":
                st.markdown(f'<span class="badge-rag">本地 0.8B 模型生成 · {adv.get("latency_s", 0):.1f}s · 基于 {len(similar)} 条相似 JD</span>', unsafe_allow_html=True)
            else:
                st.markdown(f'<span class="badge-tpl">模板生成（模型未启用或校验未通过）</span>', unsafe_allow_html=True)
            st.markdown(f'<div class="advice-box">{adv.get("advice", "")}</div>', unsafe_allow_html=True)
            if adv.get("focus_skills"):
                st.markdown("**重点补强：**" + chips(adv["focus_skills"]), unsafe_allow_html=True)
            if adv.get("cited"):
                cites = "；".join(f"[J{i}] {s['title']}" for i, s in enumerate(similar[:5], 1) if f"J{i}" in adv["cited"])
                st.markdown(f"**引用依据：** {cites}")
            if adv.get("source") != "rag" and adv.get("errors"):
                st.caption("回退原因：" + "; ".join(adv["errors"])[:200])

    with st.expander("📖 指标与输出说明（点击展开）"):
        st.markdown("""
- **匹配岗位数**：在全部 9,651 条抽取结果中，满足你当前条件的岗位数；少于 30 条时系统按 城市 → 学历 → 年限 顺序逐级放宽，并在上方提示。
- **技能需求 Top 10**：在当前匹配岗位中，要求该技能的岗位占比（岗位占比 = 要求该技能的岗位数 ÷ 匹配岗位数）。
- **差距清单**：Top 10 技能中你尚未掌握的技能，按市场需求从高到低排序，括号内为占比。
- **薪资参考**：数据集的 `normalized_salary`（年薪，美元）中位数 / P25 / P75；已剔除明显异常值（<1 万或 >100 万美元/年，共 39 条）。只有约 31% 的岗位带公开薪资，覆盖率已标注。
- **相似真实岗位**：用 bge-small-en-v1.5 把 JD 编码为 384 维向量存入 Chroma，按你的画像文本检索 Top-5；相似度 = 1 − 余弦距离。
- **RAG 建议**：把用户画像 + 统计结果 + 5 条相似 JD 作为 CONTEXT 交给本地 Qwen3.5-0.8B（JSON Schema 约束、关闭思考）；生成后校验技能/薪资/引用是否都在 CONTEXT 内，失败重试 1 次，仍失败改用模板文字。
""")


# ---------------- 概览 ----------------
def page_overview(df: pd.DataFrame):
    hero("📋 数据概览", "数据集：LinkedIn Job Postings (2023–2024)，英文北美岗位；流程：清洗 → 去重 → 本地 0.8B 结构化抽取 → 向量库 / 分析 / RAG",
         badge="数据看板", small=True)
    with st.container(border=True):
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("抽取岗位数", f"{len(df):,}", help="去重后的 9,644 条代表岗位 + 补抽 7 条评测集岗位")
        c2.metric("抽取成功率", f"{df['ok'].mean() * 100:.1f}%" if "ok" in df else "-", help="JSON Schema 约束解码 + Pydantic 校验通过率")
        c3.metric("平均技能数/条", f"{df['n_skills'].mean():.2f}" if "n_skills" in df else "-", help="每条 JD 抽取出的规范技能数量")
        c4.metric("薪资覆盖率", f"{df['salary'].notna().mean() * 100:.1f}%", help="带公开薪资（normalized_salary，已剔除异常值）的岗位占比")
        c5.metric("远程标记覆盖率", f"{df['remote'].notna().mean() * 100:.1f}%" if "remote" in df else "-", help="原文明确写出 remote/hybrid/onsite 的岗位占比")
    note("数据集说明", "数据为<b>全行业</b>招聘 JD（含医疗、销售、行政等），技术/数据岗约占 10%。抽样采用<b>不等比例分层</b>：Data Engineering、Data Science/ML 全取，Software Engineering、Data Analytics/BI 各 2,000 条，其余按人口比例分配，并带 <code>sample_weight</code> 用于还原市场占比。岗位族为标题规则映射的 8 类。")
    with st.container(border=True):
        st.markdown('<div class="section-title">岗位族分布（标题规则映射）</div>', unsafe_allow_html=True)
        vc = df["role_family_rule"].value_counts().reset_index()
        vc.columns = ["岗位族", "岗位数"]
        fig = px.bar(vc, x="岗位族", y="岗位数", text="岗位数", color="岗位族", color_discrete_sequence=px.colors.qualitative.Set2)
        fig.update_layout(showlegend=False, height=360, margin=dict(t=10, b=10))
        st.plotly_chart(fig, width="stretch")
        st.caption("说明：岗位族来自标题关键词规则（8 类：Software Engineering / Data Engineering / Data Science / ML / Data Analytics / BI / Product / Project / Design / Marketing / Sales / Finance / Other）；0.8B 模型判断的岗位族准确率仅 0.325，因此分析统一用规则映射（0.650）。")
    with st.expander("🧹 数据清洗 / 抽样 / 去重审计（点开看每步删了多少）"):
        for name, label, desc in (
            ("cleaning_audit.csv", "清洗审计", "从 123,849 条原始 JD 清洗到 110,571 条；完全重复（10.3%）是最大删除项"),
            ("sampling_summary.csv", "抽样汇总", "清洗后按岗位族不等比例抽 10,000 条；sample_weight = 层人口 / 层抽样数"),
            ("dedupe_audit.csv", "向量去重审计", "bge-small 向量 + 0.95 阈值 + 标题闸门，去掉 356 条重复（3.56%）"),
        ):
            t = read_csv_if_exists(os.path.join(OUT_DIR, name))
            if t is not None:
                st.markdown(f"**{label}** — {desc}")
                st.dataframe(t, width="stretch", hide_index=True)
    note("如何浏览", "左侧导航：<b>🎯 个性化查询</b> 是核心功能（输入条件 → 技能/薪资/差距/相似岗位 + RAG 建议）；其余 6 页是数据看板（概览、技能需求、技能组合、薪资分析、城市洞察、抽取质量与成本），每页顶部都有筛选器与阅读说明。")


# ---------------- 技能需求 ----------------
def page_skills(df: pd.DataFrame):
    hero("🧠 技能需求分析", "当前筛选岗位中最常被要求的技能 Top 20，以及技能在不同岗位族的渗透率热力图",
         badge="数据看板", small=True)
    note("怎么读", "「岗位占比」= 要求该技能的岗位数 ÷ 当前筛选岗位数（未加权）。热力图每行一个技能、每列一个岗位族，数字为该岗位族中要求该技能的岗位占比（%），只展示岗位数 ≥ 30 的岗位族。")
    d = filter_panel(df)
    if len(d) == 0:
        st.warning("当前筛选没有岗位，请放宽筛选条件")
        return
    X = skill_matrix(d)
    share = X.mean(axis=0).sort_values(ascending=False)
    top = share.head(20).reset_index()
    top.columns = ["技能", "岗位占比"]
    top["岗位占比"] = (top["岗位占比"] * 100).round(1)
    with st.container(border=True):
        st.markdown('<div class="section-title">技能需求 Top 20</div>', unsafe_allow_html=True)
        fig = px.bar(top.iloc[::-1], x="岗位占比", y="技能", orientation="h", text="岗位占比",
                     color="岗位占比", color_continuous_scale="Blues")
        fig.update_layout(height=520, coloraxis_showscale=False, margin=dict(l=4, r=20, t=6, b=6))
        st.plotly_chart(fig, width="stretch")
        st.caption(f"基于当前筛选的 {len(d):,} 个岗位；百分比越高表示该技能在该条件下越通用。")
    with st.container(border=True):
        st.markdown('<div class="section-title">技能 × 岗位族 渗透率热力图（%）</div>', unsafe_allow_html=True)
        skills = share.head(15).index.tolist()
        roles = [r for r, g in d.groupby("role_family_rule") if len(g) >= 30]
        if roles and skills:
            mat = []
            for role in roles:
                g = d[d["role_family_rule"] == role]
                mat.append((X.loc[g.index, skills].mean(axis=0).values * 100).round(1))
            fig = px.imshow(pd.DataFrame(mat, index=roles, columns=skills), aspect="auto", text_auto=".0f",
                            color_continuous_scale="YlOrRd", labels={"color": "占比 %"})
            fig.update_layout(height=max(420, 120 + 44 * len(roles)), margin=dict(t=10, b=10))
            st.plotly_chart(fig, width="stretch")
            st.caption("颜色越深 / 数字越大 = 该岗位族越常要求该技能；用于比较不同岗位的技能侧重点。")
        else:
            st.info("筛选后岗位族样本不足（需 ≥ 30 条），无法绘制热力图")
    with st.expander("📄 查看完整 Top 20 数据表"):
        st.dataframe(top, width="stretch", hide_index=True)


# ---------------- 技能组合 ----------------
def page_cooccur(df: pd.DataFrame):
    hero("🔗 技能组合分析", "哪些技能经常被同时要求？支持度（support）看常见程度，提升度（lift）看关联强度",
         badge="数据看板", small=True)
    note("怎么读", "<b>支持度 support</b> = 两个技能同时出现在同一岗位的比例；<b>提升度 lift</b> = 实际同时出现比例 ÷ 两技能各自出现概率的乘积。lift &gt; 1 表示经常一起出现（如 SQL + Python 的 lift ≈ 10.8，说明两者强相关）；只用岗位占比 ≥ 2% 的技能、支持度 ≥ 1% 的组合。")
    d = filter_panel(df)
    if len(d) < 30:
        st.warning("样本太少（< 30），组合统计不稳定，请放宽筛选")
        return
    with st.spinner("计算技能共现…"):
        t = cooccurrence_tables(d, min_support=0.01, top_pairs=60, top_triples=30)
    pairs, triples = t["skill_pairs"], t["skill_triples"]
    if pairs is not None and len(pairs):
        with st.container(border=True):
            st.markdown('<div class="section-title">技能对 Top 30（按 lift 排序）</div>', unsafe_allow_html=True)
            p = pairs.sort_values("lift", ascending=False).head(30).copy()
            p["support_pct"] = (p["support"] * 100).round(1)
            p = p.rename(columns={"skill_a": "技能 A", "skill_b": "技能 B", "support_pct": "支持度 %", "jd_count": "岗位数"})
            st.dataframe(p[["技能 A", "技能 B", "支持度 %", "lift", "岗位数"]], width="stretch", hide_index=True)
            st.caption("按 lift 从高到低排序：lift 越高，说明两技能越倾向于被同一岗位同时要求。")
    if triples is not None and len(triples):
        with st.container(border=True):
            st.markdown('<div class="section-title">技能三元组 Top 15（按支持度排序）</div>', unsafe_allow_html=True)
            tt = triples.head(15).copy()
            tt["support_pct"] = (tt["support"] * 100).round(1)
            tt = tt.rename(columns={"skill_a": "技能 A", "skill_b": "技能 B", "skill_c": "技能 C", "support_pct": "支持度 %", "jd_count": "岗位数"})
            st.dataframe(tt[["技能 A", "技能 B", "技能 C", "支持度 %", "lift", "岗位数"]], width="stretch", hide_index=True)
            st.caption("三元组 = 三个技能同时出现在同一岗位的比例（仅在前 25 个高频技能中搜索）。")
    net = os.path.join(OUT_DIR, "figures", "fig_cooccur_network.html")
    if os.path.exists(net):
        import streamlit.components.v1 as components
        with st.container(border=True):
            st.markdown('<div class="section-title">技能共现网络（全量数据预计算）</div>', unsafe_allow_html=True)
            st.caption("节点大小 = 技能岗位占比，边粗细 = 同时出现比例；可拖动/滚轮缩放。")
            components.html(open(net, encoding="utf-8").read(), height=620)


# ---------------- 薪资 ----------------
def page_salary(df: pd.DataFrame):
    hero("💰 薪资分析", "按岗位族、城市、经验的薪资分布，以及同一岗位族内掌握某技能的薪资溢价",
         badge="数据看板", small=True)
    d_sal = df[df["salary"].notna()]
    dropped = int(df["salary_raw"].notna().sum() - df["salary"].notna().sum()) if "salary_raw" in df else 0
    note("数据说明", f"薪资字段为数据集提供的 <code>normalized_salary</code>（年薪，美元）。已剔除异常值（&lt;1 万或 &gt;100 万美元/年，共 {dropped} 条，如把时薪 80 标为年薪、1 条 47M 数据错误）。"
                   f"当前筛选 {len(df):,} 个岗位中 {len(d_sal):,} 个带公开薪资（覆盖率 {len(d_sal) / max(len(df), 1) * 100:.1f}%）——<b>结论只代表有公开薪资的岗位</b>。箱线图用中位数与四分位区间描述，已隐藏离群点。")
    d = filter_panel(df)
    d_sal = d[d["salary"].notna()]
    if len(d_sal) == 0:
        st.warning("当前筛选下没有薪资样本，请放宽筛选条件")
        return
    with st.container(border=True):
        st.markdown('<div class="section-title">薪资分布（按岗位族）</div>', unsafe_allow_html=True)
        order = d_sal.groupby("role_family_rule")["salary"].median().sort_values(ascending=False).index.tolist()
        fig = px.box(d_sal, x="role_family_rule", y="salary", color="role_family_rule",
                     category_orders={"role_family_rule": order}, points=False)
        y_max = float(d_sal["salary"].quantile(0.995)) * 1.12
        fig.update_layout(showlegend=False, height=420, xaxis_title="岗位族", yaxis_title="年薪（USD）", margin=dict(t=10, b=10))
        fig.update_yaxes(range=[0, y_max], tickprefix="$", tickformat=",.0f")
        fig.update_xaxes(tickangle=-15)
        st.plotly_chart(fig, width="stretch")
        st.caption("箱体 = P25~P75，中间横线 = 中位数；纵轴截断到 99.5 分位（已剔除异常值），横轴岗位族按中位数从高到低排序。")
    c_left, c_right = st.columns([1, 1.2])
    with c_left:
        with st.container(border=True):
            st.markdown('<div class="section-title">城市薪资中位数 Top 12</div>', unsafe_allow_html=True)
            g = d_sal[d_sal["city_clean"] != ""].groupby("city_clean")["salary"].agg(["count", "median"]).reset_index()
            g = g[g["count"] >= 20].sort_values("median", ascending=False).head(12)
            if len(g):
                fig = px.bar(g, x="city_clean", y="median", text=g["median"].round(0).astype(int), hover_data=["count"],
                             color="median", color_continuous_scale="Greens")
                fig.update_layout(height=400, coloraxis_showscale=False, xaxis_title="城市", yaxis_title="中位年薪（USD）", margin=dict(t=10, b=10))
                fig.update_yaxes(tickprefix="$", tickformat=",.0f")
                st.plotly_chart(fig, width="stretch")
                st.caption("仅显示带薪资样本 ≥ 20 的城市；悬停可看样本量。")
            else:
                st.info("当前筛选下没有满足样本量（≥20）的城市")
    with c_right:
        with st.container(border=True):
            st.markdown('<div class="section-title">经验年限与薪资</div>', unsafe_allow_html=True)
            rows = []
            e = pd.to_numeric(d_sal["min_experience_years"], errors="coerce")
            for label, mask in (("0-1年", e <= 1), ("2-3年", (e >= 2) & (e <= 3)), ("4-5年", (e >= 4) & (e <= 5)),
                                ("6-9年", (e >= 6) & (e <= 9)), ("10年+", e >= 10)):
                s = d_sal.loc[mask, "salary"]
                if len(s) >= 5:
                    rows.append({"经验要求": label, "岗位数": int(len(s)), "中位薪资": int(s.median())})
            if rows:
                ex = pd.DataFrame(rows)
                fig = px.bar(ex, x="经验要求", y="中位薪资", text="中位薪资", color="中位薪资", color_continuous_scale="Purples")
                fig.update_layout(height=230, coloraxis_showscale=False, margin=dict(t=10, b=10))
                fig.update_yaxes(tickprefix="$", tickformat=",.0f")
                st.plotly_chart(fig, width="stretch")
                st.caption("按 0.8B 抽取的最低经验年限分组（未写明的岗位不计入）。样本量："
                           + "，".join(f"{r['经验要求']}={r['岗位数']}" for r in rows))
            else:
                st.info("经验分组样本不足")
            with st.expander("什么是技能薪资溢价？"):
                st.markdown("在同一岗位族内，比较「要求技能 S 的岗位」与「不要求技能 S 的岗位」的薪资中位数之差（两组各需 ≥ 30 条有薪资记录）。**溢价为正** 说明该技能在该岗位族与更高薪资相关，但不等于因果。")
    with st.container(border=True):
        st.markdown('<div class="section-title">技能薪资溢价（同一岗位族内，两组各 ≥ 30 条）</div>', unsafe_allow_html=True)
        with st.spinner("计算技能溢价…"):
            prem = salary_tables(d, min_group=30)["skill_premium"]
        if prem is not None and len(prem):
            show = prem.head(30).copy()
            show["premium_pct"] = show["premium_pct"].astype(str) + "%"
            show = show.rename(columns={"role_family": "岗位族", "skill": "技能", "n_yes": "有技能数", "n_no": "无技能数",
                                        "median_yes": "有技能中位数", "median_no": "无技能中位数", "premium": "溢价(美元)", "premium_pct": "溢价%"})
            st.dataframe(show[["岗位族", "技能", "有技能数", "无技能数", "有技能中位数", "无技能中位数", "溢价(美元)", "溢价%"]],
                         width="stretch", hide_index=True)
            st.caption("按溢价百分比从高到低排序；仅统计当前筛选条件下同时满足两组样本量要求的组合。")
        else:
            st.info("当前筛选下没有同时满足两组各 ≥30 条的技能-岗位族组合")


# ---------------- 城市 ----------------
def page_city(df: pd.DataFrame):
    hero("📍 城市洞察", "不同城市的岗位数量、薪资水平与技能需求差异",
         badge="数据看板", small=True)
    note("怎么读", "先看岗位数 Top 20 城市分布；再选择某个城市查看其岗位数、薪资中位数与技能需求 Top 15。城市来自数据集 location 字段第一段（已过滤 United States / Remote 等非城市值）。")
    d = filter_panel(df)
    d = d[d["city_clean"] != ""]
    if len(d) == 0:
        st.warning("当前筛选没有带城市信息的岗位")
        return
    g = d.groupby("city_clean").agg(job_n=("job_id", "count"), salary_n=("salary", lambda s: int(s.notna().sum())),
                                    median_salary=("salary", "median")).reset_index()
    g = g.sort_values("job_n", ascending=False).head(20)
    with st.container(border=True):
        st.markdown('<div class="section-title">岗位数 Top 20 城市</div>', unsafe_allow_html=True)
        fig = px.bar(g, x="city_clean", y="job_n", text="job_n", color="job_n", color_continuous_scale="Teal")
        fig.update_layout(height=380, coloraxis_showscale=False, xaxis_title="城市", yaxis_title="岗位数", margin=dict(t=10, b=10))
        st.plotly_chart(fig, width="stretch")
        st.caption(f"基于当前筛选的 {len(d):,} 个带城市信息的岗位。")
    cities = g["city_clean"].tolist()
    city = st.selectbox("👇 选择城市查看详情", cities, key="city_detail_select")
    if city:
        cg = d[d["city_clean"] == city]
        with st.container(border=True):
            st.markdown(f'<div class="section-title">🏙️ {city} 详情</div>', unsafe_allow_html=True)
            c1, c2, c3 = st.columns(3)
            c1.metric("岗位数", f"{len(cg):,}")
            sal = cg["salary"].dropna()
            c2.metric("薪资中位数", f"${int(sal.median()):,}" if len(sal) >= 5 else "样本不足", help="仅统计带公开薪资的岗位")
            c3.metric("薪资样本", f"{len(sal):,}（覆盖 {len(sal) / max(len(cg), 1) * 100:.0f}%）")
            Xc = skill_matrix(cg)
            if Xc.shape[1]:
                s = Xc.mean(axis=0).sort_values(ascending=False).head(15).reset_index()
                s.columns = ["技能", "岗位占比"]
                s["岗位占比"] = (s["岗位占比"] * 100).round(1)
                fig = px.bar(s.iloc[::-1], x="岗位占比", y="技能", orientation="h", text="岗位占比", color="岗位占比", color_continuous_scale="Blues")
                fig.update_layout(height=430, coloraxis_showscale=False, margin=dict(t=10, b=10))
                st.plotly_chart(fig, width="stretch")
                st.caption("该城市当前筛选下最常要求的技能（岗位占比 %）。")


# ---------------- 抽取质量与成本 ----------------
def page_quality(df: pd.DataFrame):
    hero("✅ 抽取质量与成本", "人工 gold 集评测、基线对比、5 组消融实验与推理耗时统计——证明本地 0.8B 抽取“用得扎实”",
         badge="数据看板", small=True)
    note("怎么读", "技能 P/R/F1 为集合级微平均（P=抽对的技能/抽取总数，R=抽对的/标准答案总数）；学历/城市/远程/年限为字段准确率；岗位族准确率低（0.325），分析层改用标题规则映射（0.650）。评测基于 200 条 gold 集（AI 辅助初标+统一口径校验，详见报告与 README 说明）。")
    with st.container(border=True):
        c1, c2, c3, c4 = st.columns(4)
        lat = df["latency_ms"].astype(float) / 1000 if "latency_ms" in df else pd.Series(dtype=float)
        c1.metric("平均延迟/条", f"{lat.mean():.2f}s" if len(lat) else "-", help="8 路并行下每条请求的平均等待时间（全量 9,644 条：113.3 分钟，1.42 条/秒）")
        c2.metric("平均 prompt tokens", f"{df['prompt_tokens'].mean():.0f}" if "prompt_tokens" in df else "-", help="每条 JD 提示词平均 token 数")
        c3.metric("平均 completion tokens", f"{df['completion_tokens'].mean():.0f}" if "completion_tokens" in df else "-", help="每条抽取结果平均 token 数")
        c4.metric("JSON 成功率", f"{df['ok'].mean() * 100:.1f}%" if "ok" in df else "-", help="约束解码 + 校验通过率")
    report = os.path.abspath(os.path.join(ROOT, "outputs", "evaluation_report.md"))
    if os.path.exists(report):
        with st.container(border=True):
            st.markdown('<div class="section-title">📄 评测与消融报告（outputs/evaluation_report.md）</div>', unsafe_allow_html=True)
            st.markdown(open(report, encoding="utf-8").read())
    else:
        st.info("评测报告尚未生成（运行 `python scripts/run_eval.py --report`）")
    if len(lat):
        with st.container(border=True):
            st.markdown('<div class="section-title">⏱️ 抽取延迟分布（8 路并行）</div>', unsafe_allow_html=True)
            fig = px.histogram(lat.clip(upper=lat.quantile(0.99)), nbins=40, labels={"value": "单条延迟（秒）", "count": "岗位数"})
            fig.update_layout(showlegend=False, height=320, margin=dict(t=10, b=10))
            st.plotly_chart(fig, width="stretch")
            st.caption(f"中位延迟 {lat.median():.2f}s（8 路并发）；全量 9,644 条实测耗时 113.3 分钟，显存峰值 2971 MiB。")


def main():
    path = os.path.join(abspath(CFG["paths"]["processed"]), "jobs_extracted.parquet")
    if not os.path.exists(path):
        st.error(f"缺少抽取结果 {path}，请先运行 `python scripts/run_pipeline.py --stage extract`")
        return
    df = load_df(path)

    with st.sidebar:
        st.markdown('<div class="brand">📊 招聘 JD 技能分析</div>', unsafe_allow_html=True)
        st.caption("大数据应用综合实习 II · 本地 Qwen3.5-0.8B + Chroma")
        st.divider()
        sel = st.radio("导航", [x[0] for x in NAV], index=0, label_visibility="collapsed")
        page = dict(NAV)[sel]
        st.divider()
        st.caption("🎯 个性化查询 = 核心功能\n\n其余页面 = 数据看板\n\n数据：LinkedIn Job Postings（北美/英语岗位）")

    if page == "personalize":
        page_personalize(df)
    elif page == "overview":
        page_overview(df)
    elif page == "skills":
        page_skills(df)
    elif page == "cooccur":
        page_cooccur(df)
    elif page == "salary":
        page_salary(df)
    elif page == "city":
        page_city(df)
    elif page == "quality":
        page_quality(df)


if __name__ == "__main__":
    main()
