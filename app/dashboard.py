"""Streamlit 看板 + 个性化查询页（Apple / macOS 风格）。

启动：
    .venv\\Scripts\\python.exe -m streamlit run app/dashboard.py
导航：个性化查询（默认首页/核心功能）→ 概览、技能需求、技能组合、薪资、城市、评测与成本
"""
import os
import sys

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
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

st.set_page_config(page_title="招聘 JD 技能分析", page_icon="◉", layout="wide", initial_sidebar_state="expanded")
CFG = load_config()
OUT_DIR = abspath(CFG["paths"]["outputs"])
ACCENT = "#0071E3"
INK = "#1D1D1F"
MUTED = "#6E6E73"
LINE = "#E5E5EA"
FONT_STACK = '-apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "Segoe UI Variable", "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif'

# ---------------- 视觉样式（浅色、克制、系统设置质感） ----------------
CSS = f"""
<style>
html, body, [class*="css"] {{ font-family: {FONT_STACK}; }}
.stApp {{ background: #F5F5F7; color: {INK}; }}
.block-container {{ padding-top: 2.0rem; padding-bottom: 4rem; max-width: 1160px; }}
#MainMenu, footer {{ visibility: hidden; }}

/* 侧边栏：macOS 系统设置式 */
section[data-testid="stSidebar"] {{ background: #F2F2F7; border-right: 1px solid {LINE}; }}
section[data-testid="stSidebar"] * {{ color: {INK} !important; }}
section[data-testid="stSidebar"] .stRadio > div {{ gap: 1px; }}
section[data-testid="stSidebar"] .stRadio label {{ padding: 8px 12px; border-radius: 9px; margin: 0; font-size: 14px; transition: background .12s ease; }}
section[data-testid="stSidebar"] .stRadio label:has(input:checked) {{ background: #FFFFFF; box-shadow: 0 1px 2px rgba(0,0,0,.07), 0 0 0 .5px rgba(0,0,0,.04); font-weight: 600; }}
section[data-testid="stSidebar"] .stRadio label:hover {{ background: rgba(0,0,0,.045); }}
section[data-testid="stSidebar"] .stRadio > div > label:first-child {{ margin-bottom: 10px; padding-bottom: 14px; border-bottom: 1px solid #DCDCE1; border-radius: 9px 9px 0 0; }}
.side-brand {{ font-size: 17px; font-weight: 700; letter-spacing: -.2px; margin-bottom: 1px; }}
.side-sub {{ font-size: 11.5px; color: #86868B !important; letter-spacing: .2px; }}
.side-label {{ font-size: 11px; font-weight: 600; color: #86868B !important; letter-spacing: .6px; text-transform: uppercase; margin: 14px 0 4px 12px; }}

/* 页头 */
.page-head {{ margin: 2px 0 20px 0; }}
.eyebrow {{ color: {ACCENT}; font-size: 11.5px; font-weight: 700; letter-spacing: 1.1px; text-transform: uppercase; margin-bottom: 6px; }}
.page-head h1 {{ font-size: 32px; font-weight: 700; letter-spacing: -.6px; color: {INK}; margin: 0 0 8px 0; line-height: 1.15; }}
.page-head p {{ color: {MUTED}; font-size: 15.5px; line-height: 1.65; margin: 0; max-width: 760px; }}

/* 卡片 */
div[data-testid="stVerticalBlockBorderWrapper"] {{ background: #FFFFFF; border: 1px solid {LINE}; border-radius: 16px;
  box-shadow: 0 1px 2px rgba(0,0,0,.035); padding: 4px; }}
.sec-head {{ display: flex; align-items: baseline; justify-content: space-between; margin: 2px 0 6px 0; }}
.sec-title {{ font-size: 15.5px; font-weight: 650; color: {INK}; letter-spacing: -.1px; }}
.sec-note {{ font-size: 12px; color: #86868B; }}

/* 说明条 */
.guide {{ background: #FFFFFF; border: 1px solid {LINE}; border-radius: 12px; padding: 11px 15px; margin: 0 0 16px 0;
  color: #424245; font-size: 13px; line-height: 1.7; }}
.guide b {{ color: {INK}; font-weight: 600; }}
.warn-box {{ background: #FFFBEB; border: 1px solid #FDE68A; color: #92400E; border-radius: 12px; padding: 10px 14px; font-size: 13px; margin-bottom: 12px; }}

/* 指标 */
[data-testid="stMetricLabel"] {{ color: {MUTED}; font-size: 12.5px; }}
[data-testid="stMetricValue"] {{ font-size: 27px; font-weight: 650; color: {INK}; letter-spacing: -.4px; }}

/* 差距清单（编号列表） */
.gap-row {{ display: flex; align-items: center; padding: 9px 2px; border-bottom: 1px solid #F0F0F2; font-size: 14px; }}
.gap-row:last-child {{ border-bottom: none; }}
.gap-rank {{ width: 30px; color: #86868B; font-size: 12px; font-variant-numeric: tabular-nums; }}
.gap-name {{ flex: 1; color: {INK}; font-weight: 500; }}
.gap-val {{ color: {MUTED}; font-size: 12.5px; font-variant-numeric: tabular-nums; }}
.gap-first .gap-name {{ color: {ACCENT}; font-weight: 650; }}

/* RAG 建议 */
.advice-box {{ background: #F5F5F7; border: 1px solid {LINE}; border-radius: 12px; padding: 16px 20px; margin-top: 10px;
  font-size: 14.5px; line-height: 1.95; color: {INK}; white-space: pre-wrap; }}
.status-line {{ font-size: 12px; color: #86868B; display: flex; align-items: center; gap: 7px; margin: 2px 0 8px 0; }}
.dot {{ width: 7px; height: 7px; border-radius: 50%; display: inline-block; }}
.dot-ok {{ background: #34C759; }}
.dot-tpl {{ background: #FF9F0A; }}
.inline-label {{ font-size: 12.5px; color: {MUTED}; margin: 10px 0 2px 0; }}
.inline-val {{ font-size: 13.5px; color: {INK}; }}

/* 按钮与控件：轻微圆角 + 克制的蓝 */
.stButton > button, .stFormSubmitButton > button {{ border-radius: 10px; font-weight: 550; font-size: 14px; }}
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {{ background: {ACCENT}; border-color: {ACCENT}; }}
.stButton > button[kind="primary"]:hover, .stFormSubmitButton > button[kind="primary"]:hover {{ background: #0077ED; border-color: #0077ED; }}
div[data-baseweb="select"] > div, .stMultiSelect div[data-baseweb="select"] > div {{ border-radius: 10px; }}
.stTextInput input, .stNumberInput input {{ border-radius: 10px; }}
[data-testid="stExpander"] details {{ border-radius: 12px; border-color: {LINE}; background: #FFFFFF; }}
[data-testid="stExpander"] summary {{ font-size: 13.5px; font-weight: 550; color: {INK}; }}
.stDataFrame {{ border-radius: 12px; }}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)

NAV = [
    ("个性化查询", "personalize"),
    ("概览", "overview"),
    ("技能需求", "skills"),
    ("技能组合", "cooccur"),
    ("薪资", "salary"),
    ("城市", "city"),
    ("评测与成本", "quality"),
]


@st.cache_data(show_spinner=False)
def load_df(path: str) -> pd.DataFrame:
    return load_extracted(CFG, path)


@st.cache_data(show_spinner=False)
def read_csv_if_exists(path: str) -> pd.DataFrame | None:
    return pd.read_csv(path, encoding="utf-8-sig") if os.path.exists(path) else None


def header(eyebrow: str, title: str, subtitle: str):
    st.markdown(f'<div class="page-head"><div class="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{subtitle}</p></div>',
                unsafe_allow_html=True)


def guide(body: str):
    st.markdown(f'<div class="guide">{body}</div>', unsafe_allow_html=True)


def sec_title(title: str, note: str = ""):
    right = f'<span class="sec-note">{note}</span>' if note else ""
    st.markdown(f'<div class="sec-head"><span class="sec-title">{title}</span>{right}</div>', unsafe_allow_html=True)


def style_fig(fig, height: int | None = None):
    """统一图表风格：透明底、浅灰网格、系统字体。"""
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", showlegend=False,
        font=dict(family=FONT_STACK, size=12, color=INK),
        margin=dict(l=6, r=18, t=8, b=8),
        hoverlabel=dict(bgcolor="#FFFFFF", bordercolor="#D2D2D7", font=dict(family=FONT_STACK, size=12, color=INK)),
    )
    fig.update_xaxes(gridcolor="#EEEFF2", zeroline=False, linecolor="#D2D2D7", tickfont=dict(size=11, color=MUTED), title_font=dict(size=12, color=MUTED))
    fig.update_yaxes(gridcolor="#EEEFF2", zeroline=False, linecolor="#D2D2D7", tickfont=dict(size=11, color=MUTED), title_font=dict(size=12, color=MUTED))
    if height:
        fig.update_layout(height=height)
    return fig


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
    city_opts = df["city_clean"].replace("", pd.NA).dropna().value_counts().head(30).index.tolist()
    role_opts = sorted(df["role_family_rule"].dropna().unique().tolist())
    with st.container(border=True):
        sec_title("筛选", "不选 = 全部；改动后本页图表实时联动")
        c1, c2, c3, c4 = st.columns([1.7, 1.7, 1.0, 1.1])
        roles = c1.multiselect("岗位族", role_opts, key="f_roles", placeholder="全部岗位族")
        cities = c2.multiselect("城市（Top 30）", city_opts, key="f_cities", placeholder="全部城市")
        remote = c3.selectbox("办公形式", ["全部", "remote", "hybrid", "onsite", "未提及"], key="f_remote")
        exp = c4.selectbox("经验要求", ["全部", "不限/未写", "0-1年", "2-3年", "4-5年", "6-9年", "10年+"], key="f_exp")
        d = apply_filters(df, roles, cities, remote, exp)
        left, right = st.columns([6, 1])
        left.caption(f"当前筛选 **{len(d):,}** / {len(df):,} 个岗位（{len(d) / max(len(df), 1) * 100:.1f}%）")
        right.button("重置", key="reset_filters_btn", on_click=_reset_filters, width="stretch")
    return d


# ---------------- 个性化查询（核心功能，首页） ----------------
def page_personalize(df: pd.DataFrame):
    header("核心功能",
           "个性化求职分析",
           "输入你的目标岗位与现有技能，查看市场技能要求、你的差距清单、薪资参考与相似真实岗位；并由本地 Qwen3.5-0.8B 基于检索结果生成一段建议。")

    top_cities = df["city_clean"].replace("", pd.NA).dropna().value_counts().head(30).index.tolist()
    role_opts = sorted(df["role_family_rule"].dropna().unique().tolist())
    with st.container(border=True):
        sec_title("条件", "岗位族必填，其余可选")
        with st.form("profile_form"):
            c1, c2, c3 = st.columns(3)
            role = c1.selectbox("目标岗位族", role_opts, index=role_opts.index("Data Analytics / BI") if "Data Analytics / BI" in role_opts else 0)
            city = c2.selectbox("目标城市（可选）", ["不限"] + top_cities, index=1 if "New York" in top_cities else 0)
            education = c3.selectbox("学历（可选）", ["不限", "high_school", "associate", "bachelor", "master", "phd"], index=3)
            c4, c5 = st.columns([1, 2.4])
            no_year_limit = c4.checkbox("不限工作年限", value=False)
            years = c5.slider("工作年限（年）", 0, 15, 1, disabled=no_year_limit)
            user_skills = st.multiselect("已有技能（可多选）", sorted(SKILL_NAMES), default=["Python", "SQL", "Excel"])
            submitted = st.form_submit_button("开始分析", type="primary", width="stretch")
        st.caption("示例：Data Analytics / BI · New York · bachelor · 1 年 · Python / SQL / Excel")

    if submitted:
        profile = {
            "role_family": role, "city": None if city == "不限" else city,
            "education": None if education == "不限" else education,
            "years": None if no_year_limit else int(years), "user_skills": user_skills,
        }
        with st.spinner("正在计算…"):
            res = run_query(df, CFG, **profile, with_advice=False)
        st.session_state["query"] = {"profile": profile, "result": res}
        st.session_state.pop("advice", None)

    q = st.session_state.get("query")
    if not q:
        with st.container(border=True):
            sec_title("你将得到什么")
            a, b, c, d = st.columns(4)
            a.markdown("**技能需求**\n\n该条件下最常要求的技能 Top 10 与常见组合。")
            b.markdown("**薪资参考**\n\n市场薪资中位数与四分位区间，附样本量与覆盖率。")
            c.markdown("**差距清单**\n\n高频技能中你尚未掌握的，按市场需求排序。")
            d.markdown("**AI 建议**\n\n本地 0.8B 基于统计与检索到的相似 JD 生成一段建议。")
        return

    profile, res = q["profile"], q["result"]
    stats, similar = res["stats"], res["similar_jds"]
    sal = stats["salary"]

    with st.container(border=True):
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("匹配岗位", f"{res['n_jobs']:,}", help="满足你全部条件的岗位数；少于 30 条时会自动放宽条件并在下方提示")
        m2.metric("薪资中位数", f"${int(sal['median']):,}" if sal["median"] is not None else "样本不足", help="仅统计带公开薪资字段的岗位（已剔除异常值）")
        m3.metric("薪资覆盖率", f"{sal['coverage'] * 100:.1f}%", help="有公开薪资的岗位数 ÷ 匹配岗位数")
        m4.metric("相似岗位", f"{len(similar)}", help="向量库检索到的 Top-5 真实 JD")
        for n in res["relax_notes"]:
            st.markdown(f'<div class="warn-box" style="margin-top:8px">{n}</div>', unsafe_allow_html=True)

    if res["n_jobs"] == 0:
        st.error("没有匹配的岗位，请调整条件后重试")
        return

    left, right = st.columns([1.2, 1], gap="small")
    with left:
        with st.container(border=True):
            sec_title("需要掌握的技能", "Top 10 · 岗位占比")
            t = pd.DataFrame(stats["top_skills"])
            if len(t):
                t["占比 %"] = (t["share"] * 100).round(1)
                fig = px.bar(t.iloc[::-1], x="占比 %", y="skill", orientation="h", text="占比 %", color_discrete_sequence=[ACCENT])
                fig.update_traces(textposition="outside", textfont=dict(size=11, color=MUTED), marker_line_width=0)
                fig.update_xaxes(range=[0, float(t["占比 %"].max()) * 1.18])
                fig.update_layout(yaxis_title="", xaxis_title="岗位占比（%）", bargap=0.38)
                style_fig(fig, height=360)
                st.plotly_chart(fig, width="stretch")
                st.caption("岗位占比 = 要求该技能的岗位数 ÷ 当前匹配岗位数。")
            else:
                st.info("样本中未抽取到技能")
    with right:
        with st.container(border=True):
            sec_title("技能差距", "按市场需求排序")
            gap = stats["gap"]
            if gap:
                rows = []
                for i, g in enumerate(gap[:8], 1):
                    cls = "gap-row gap-first" if i == 1 else "gap-row"
                    rows.append(f'<div class="{cls}"><span class="gap-rank">{i:02d}</span><span class="gap-name">{g["skill"]}</span><span class="gap-val">{g["share"] * 100:.0f}%</span></div>')
                st.markdown("".join(rows), unsafe_allow_html=True)
                st.caption("仅列出高频技能中你尚未掌握的；百分比为要求该技能的岗位占比。")
            else:
                st.success("你的已有技能已覆盖全部 Top 10 高频技能")
                st.caption("可以继续用项目经验巩固。")
        with st.container(border=True):
            sec_title("薪资参考", "仅含有公开薪资的岗位")
            if sal["median"] is not None:
                s1, s2, s3 = st.columns(3)
                s1.metric("中位数", f"${int(sal['median']):,}")
                s2.metric("P25", f"${int(sal['p25']):,}")
                s3.metric("P75", f"${int(sal['p75']):,}")
                st.progress(min(sal["coverage"], 1.0), text=f"有薪资样本 {sal['salary_n']} 条 · 覆盖率 {sal['coverage'] * 100:.1f}%")
                st.caption("P25–P75 为中间 50% 岗位的薪资区间；覆盖率较低时仅作方向参考。")
            else:
                st.info("该条件下没有足够的公开薪资样本")

    with st.container(border=True):
        sec_title("常见技能组合")
        cb = pd.DataFrame(stats["combos"])
        if len(cb):
            cb["同时出现 %"] = (cb["support"] * 100).round(1)
            cb = cb.rename(columns={"skill_a": "技能 A", "skill_b": "技能 B", "jd_count": "岗位数"})
            st.dataframe(cb[["技能 A", "技能 B", "同时出现 %", "岗位数"]], width="stretch", hide_index=True)
            st.caption("同时出现比例 = 两技能被同一岗位同时要求的比例，可作为学习组合参考。")
        else:
            st.caption("样本较少，未发现明显技能组合（同时出现比例 ≥ 5%）")

    with st.container(border=True):
        sec_title("相似真实岗位", "向量检索 Top-5")
        if similar:
            sd = pd.DataFrame([{
                "相似度": s["similarity"], "职位": s["title"], "公司": s["company"], "城市": s["city"],
                "要求技能": ", ".join(s["skills"][:8]) or "-",
            } for s in similar])
            st.dataframe(sd, width="stretch", hide_index=True, column_config={
                "相似度": st.column_config.ProgressColumn("相似度", min_value=0.0, max_value=1.0, format="%.2f"),
            })
            st.caption("bge-small-en-v1.5 向量 + Chroma，在 1 万条 JD 中按余弦相似度检索；相似度越高越贴近你的画像。")
        else:
            st.caption("未检索到相似岗位（请确认向量库已构建）")

    with st.container(border=True):
        sec_title("AI 建议", "RAG · 本地 Qwen3.5-0.8B")
        st.caption(f"仅基于上面的统计结果与 {len(similar)} 条相似 JD 生成，不联网；生成后校验技能、薪资与引用，不通过自动回退模板。")
        if st.button("生成个性化建议", type="primary", key="rag_btn"):
            with st.spinner("本地模型生成中…"):
                adv = generate_advice(profile, stats, similar, CFG)
            st.session_state["advice"] = adv
        adv = st.session_state.get("advice")
        if adv:
            if adv.get("source") == "rag":
                status = f'<span class="dot dot-ok"></span>本地模型生成 · {adv.get("latency_s", 0):.1f}s · 基于 {len(similar)} 条相似 JD'
            else:
                status = '<span class="dot dot-tpl"></span>模板生成（模型未启用或校验未通过）'
            st.markdown(f'<div class="status-line">{status}</div>', unsafe_allow_html=True)
            st.markdown(f'<div class="advice-box">{adv.get("advice", "")}</div>', unsafe_allow_html=True)
            if adv.get("focus_skills"):
                st.markdown('<div class="inline-label">重点补强</div>', unsafe_allow_html=True)
                st.markdown(f'<div class="inline-val">{" · ".join(adv["focus_skills"])}</div>', unsafe_allow_html=True)
            if adv.get("cited"):
                cites = "　".join(f'[{i}] {s["title"]}' for i, s in enumerate(similar[:5], 1) if f"J{i}" in adv["cited"])
                st.markdown('<div class="inline-label">引用依据</div>', unsafe_allow_html=True)
                st.markdown(f'<div class="inline-val">{cites}</div>', unsafe_allow_html=True)
            if adv.get("source") != "rag" and adv.get("errors"):
                st.caption("回退原因：" + "; ".join(adv["errors"])[:180])

    with st.expander("指标与输出说明"):
        st.markdown("""
- **匹配岗位**：9,651 条抽取结果中满足当前条件的岗位数；少于 30 条时按 城市 → 学历 → 年限 顺序逐级放宽并在上方提示。
- **技能需求 Top 10**：当前匹配岗位中要求该技能的岗位占比。
- **技能差距**：Top 10 高频技能中你尚未掌握的，按岗位占比降序；括号内为占比。
- **薪资参考**：`normalized_salary`（年薪/美元）的中位数 / P25 / P75；已剔除明显异常值（<1 万或 >100 万美元/年，共 39 条）。约 31% 岗位带公开薪资。
- **相似真实岗位**：bge-small-en-v1.5 将 JD 编码为 384 维向量存入 Chroma，按你的画像文本检索 Top-5；相似度 = 1 − 余弦距离。
- **AI 建议（RAG）**：用户画像 + 统计结果 + 5 条相似 JD 作为上下文交给本地 0.8B 模型（JSON Schema 约束、关闭思考）；校验技能/薪资/引用均在上下文内，失败重试 1 次，仍失败改用模板。
""")


# ---------------- 概览 ----------------
def page_overview(df: pd.DataFrame):
    header("数据看板", "概览", "LinkedIn Job Postings (2023–2024)，英文北美岗位；流程：清洗 → 去重 → 本地 0.8B 抽取 → 向量库 / 分析 / RAG")
    with st.container(border=True):
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("抽取岗位", f"{len(df):,}", help="去重后的 9,644 条代表岗位 + 补抽 7 条评测集岗位")
        c2.metric("抽取成功率", f"{df['ok'].mean() * 100:.1f}%" if "ok" in df else "-", help="约束解码 + 校验通过率")
        c3.metric("平均技能/条", f"{df['n_skills'].mean():.2f}" if "n_skills" in df else "-")
        c4.metric("薪资覆盖率", f"{df['salary'].notna().mean() * 100:.1f}%", help="带公开薪资（已剔除异常值）的岗位占比")
        c5.metric("远程标记", f"{df['remote'].notna().mean() * 100:.1f}%" if "remote" in df else "-", help="原文明确写出 remote/hybrid/onsite 的比例")
    guide("数据为<b>全行业</b>招聘 JD（含医疗、销售、行政等），技术/数据岗约占 10%。抽样采用<b>不等比例分层</b>：Data Engineering、Data Science/ML 全取，Software Engineering、Data Analytics/BI 各 2,000 条，其余按人口比例分配，并带 <code>sample_weight</code> 还原市场占比。岗位族为标题规则映射的 8 类。")
    with st.container(border=True):
        sec_title("岗位族分布", "标题规则映射")
        vc = df["role_family_rule"].value_counts().reset_index()
        vc.columns = ["岗位族", "岗位数"]
        fig = px.bar(vc, x="岗位族", y="岗位数", text="岗位数", color_discrete_sequence=[ACCENT])
        fig.update_traces(textposition="outside", textfont=dict(size=11, color=MUTED), marker_line_width=0)
        fig.update_yaxes(range=[0, int(vc["岗位数"].max()) * 1.1])
        style_fig(fig, height=340)
        st.plotly_chart(fig, width="stretch")
        st.caption("8 类：Software Engineering / Data Engineering / Data Science / ML / Data Analytics / BI / Product / Project / Design / Marketing / Sales / Finance / Other；0.8B 模型判岗位族准确率仅 0.325，分析统一用规则映射（0.650）。")
    with st.expander("数据清洗 / 抽样 / 去重审计"):
        for name, label, desc in (
            ("cleaning_audit.csv", "清洗审计", "123,849 条原始 JD → 110,571 条；完全重复（10.3%）是最主要删除项"),
            ("sampling_summary.csv", "抽样汇总", "按岗位族不等比例抽 10,000 条；sample_weight = 层人口 / 层抽样数"),
            ("dedupe_audit.csv", "向量去重审计", "bge-small 向量 + 0.95 阈值 + 标题闸门，去掉 356 条重复（3.56%）"),
        ):
            t = read_csv_if_exists(os.path.join(OUT_DIR, name))
            if t is not None:
                st.markdown(f"**{label}** — {desc}")
                st.dataframe(t, width="stretch", hide_index=True)


# ---------------- 技能需求 ----------------
def page_skills(df: pd.DataFrame):
    header("数据看板", "技能需求", "当前筛选岗位中最常被要求的技能，以及技能在不同岗位族的渗透率差异")
    guide("「岗位占比」= 要求该技能的岗位数 ÷ 当前筛选岗位数（未加权）。热力图每行一个技能、每列一个岗位族，数字为该岗位族中要求该技能的岗位占比（%），仅展示岗位数 ≥ 30 的岗位族。")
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
        sec_title("技能需求 Top 20", f"基于 {len(d):,} 个岗位")
        fig = px.bar(top.iloc[::-1], x="岗位占比", y="技能", orientation="h", text="岗位占比", color_discrete_sequence=[ACCENT])
        fig.update_traces(textposition="outside", textfont=dict(size=11, color=MUTED), marker_line_width=0)
        fig.update_xaxes(range=[0, float(top["岗位占比"].max()) * 1.18], title="岗位占比（%）")
        fig.update_layout(yaxis_title="", bargap=0.38)
        style_fig(fig, height=520)
        st.plotly_chart(fig, width="stretch")
        st.caption("百分比越高表示该技能在该条件下越通用。")
    with st.container(border=True):
        sec_title("技能 × 岗位族 渗透率", "单位：%，仅显示岗位数 ≥ 30 的岗位族")
        skills = share.head(15).index.tolist()
        roles = [r for r, g in d.groupby("role_family_rule") if len(g) >= 30]
        if roles and skills:
            mat = []
            for role in roles:
                g = d[d["role_family_rule"] == role]
                mat.append((X.loc[g.index, skills].mean(axis=0).values * 100).round(1))
            fig = px.imshow(pd.DataFrame(mat, index=roles, columns=skills), aspect="auto", text_auto=".0f",
                            color_continuous_scale=["#F5F5F7", "#E1ECFB", "#8FBCF5", "#0071E3", "#00418A"],
                            labels={"color": "占比 %"})
            fig.update_traces(textfont=dict(size=11))
            style_fig(fig, height=max(400, 110 + 42 * len(roles)))
            fig.update_layout(margin=dict(t=8, b=8))
            st.plotly_chart(fig, width="stretch")
            st.caption("颜色越深 / 数字越大 = 该岗位族越常要求该技能。")
        else:
            st.info("筛选后岗位族样本不足（需 ≥ 30 条）")
    with st.expander("查看完整 Top 20 数据表"):
        st.dataframe(top, width="stretch", hide_index=True)


# ---------------- 技能组合 ----------------
def page_cooccur(df: pd.DataFrame):
    header("数据看板", "技能组合", "哪些技能经常被同时要求：支持度看常见程度，提升度看关联强度")
    guide("<b>支持度 support</b> = 两技能同时出现在同一岗位的比例；<b>提升度 lift</b> = 实际同时出现比例 ÷ 两技能各自出现概率之积。lift &gt; 1 表示倾向一起出现（如 SQL + Python 的 lift ≈ 10.8）。仅统计岗位占比 ≥ 2% 的技能、支持度 ≥ 1% 的组合。")
    d = filter_panel(df)
    if len(d) < 30:
        st.warning("样本太少（< 30），组合统计不稳定，请放宽筛选")
        return
    with st.spinner("计算技能共现…"):
        t = cooccurrence_tables(d, min_support=0.01, top_pairs=60, top_triples=30)
    pairs, triples = t["skill_pairs"], t["skill_triples"]
    if pairs is not None and len(pairs):
        with st.container(border=True):
            sec_title("技能对 Top 30", "按 lift 降序")
            p = pairs.sort_values("lift", ascending=False).head(30).copy()
            p["支持度 %"] = (p["support"] * 100).round(2)
            p = p.rename(columns={"skill_a": "技能 A", "skill_b": "技能 B", "jd_count": "岗位数"})
            st.dataframe(p[["技能 A", "技能 B", "支持度 %", "lift", "岗位数"]], width="stretch", hide_index=True)
            st.caption("lift 越高，说明两技能越倾向于被同一岗位同时要求。")
    if triples is not None and len(triples):
        with st.container(border=True):
            sec_title("技能三元组 Top 15", "按支持度降序")
            tt = triples.head(15).copy()
            tt["支持度 %"] = (tt["support"] * 100).round(2)
            tt = tt.rename(columns={"skill_a": "技能 A", "skill_b": "技能 B", "skill_c": "技能 C", "jd_count": "岗位数"})
            st.dataframe(tt[["技能 A", "技能 B", "技能 C", "支持度 %", "lift", "岗位数"]], width="stretch", hide_index=True)
            st.caption("三元组 = 三个技能同时出现在同一岗位的比例（仅在前 25 个高频技能中搜索）。")
    net = os.path.join(OUT_DIR, "figures", "fig_cooccur_network.html")
    if os.path.exists(net):
        import streamlit.components.v1 as components
        with st.container(border=True):
            sec_title("技能共现网络", "全量数据预计算 · 可拖动缩放")
            components.html(open(net, encoding="utf-8").read(), height=600)


# ---------------- 薪资 ----------------
def page_salary(df: pd.DataFrame):
    header("数据看板", "薪资分析", "按岗位族、城市、经验的薪资分布，以及同一岗位族内掌握某技能的薪资溢价")
    dropped = int(df["salary_raw"].notna().sum() - df["salary"].notna().sum()) if "salary_raw" in df else 0
    n_sal = int(df["salary"].notna().sum())
    guide(f"薪资字段为 <code>normalized_salary</code>（年薪 / 美元）。已剔除异常值（&lt;1 万或 &gt;100 万美元/年，共 {dropped} 条）。"
          f"当前 {len(df):,} 个岗位中 {n_sal:,} 个带公开薪资（覆盖率 {n_sal / max(len(df), 1) * 100:.1f}%）——<b>结论只代表有公开薪资的岗位</b>；箱线图显示中位数与四分位区间并隐藏离群点。")
    d = filter_panel(df)
    d_sal = d[d["salary"].notna()]
    if len(d_sal) == 0:
        st.warning("当前筛选下没有薪资样本，请放宽筛选条件")
        return
    with st.container(border=True):
        sec_title("薪资分布", "按岗位族 · 仅含公开薪资岗位")
        order = d_sal.groupby("role_family_rule")["salary"].median().sort_values(ascending=False).index.tolist()
        fig = px.box(d_sal, x="role_family_rule", y="salary", category_orders={"role_family_rule": order}, points=False)
        fig.update_traces(marker_color=ACCENT, line_color="#005BB5", fillcolor="rgba(0,113,227,.18)")
        y_max = float(d_sal["salary"].quantile(0.995)) * 1.12
        fig.update_yaxes(range=[0, y_max], tickprefix="$", tickformat=",.0f", title="年薪（USD）")
        fig.update_xaxes(title="", tickangle=-15)
        style_fig(fig, height=400)
        st.plotly_chart(fig, width="stretch")
        st.caption("箱体 = P25–P75，中间横线 = 中位数；纵轴截断到 99.5 分位；岗位族按中位数从高到低排序。")

    c_left, c_right = st.columns([1, 1.15], gap="small")
    with c_left:
        with st.container(border=True):
            sec_title("城市薪资中位数", "Top 12 · 样本 ≥ 20")
            g = d_sal[d_sal["city_clean"] != ""].groupby("city_clean")["salary"].agg(["count", "median"]).reset_index()
            g = g[g["count"] >= 20].sort_values("median", ascending=False).head(12)
            if len(g):
                fig = px.bar(g, x="city_clean", y="median", text=g["median"].round(0).astype(int), hover_data=["count"], color_discrete_sequence=[ACCENT])
                fig.update_traces(textposition="outside", textfont=dict(size=10.5, color=MUTED), marker_line_width=0)
                fig.update_yaxes(tickprefix="$", tickformat=",.0f", title="中位年薪（USD）", range=[0, float(g["median"].max()) * 1.18])
                fig.update_xaxes(title="")
                style_fig(fig, height=380)
                st.plotly_chart(fig, width="stretch")
                st.caption("仅显示带薪资样本 ≥ 20 的城市；悬停可看样本量。")
            else:
                st.info("当前筛选下没有满足样本量（≥20）的城市")
    with c_right:
        with st.container(border=True):
            sec_title("经验年限与薪资", "按抽取的最低经验年限分组")
            rows = []
            e = pd.to_numeric(d_sal["min_experience_years"], errors="coerce")
            for label, mask in (("0-1年", e <= 1), ("2-3年", (e >= 2) & (e <= 3)), ("4-5年", (e >= 4) & (e <= 5)),
                                ("6-9年", (e >= 6) & (e <= 9)), ("10年+", e >= 10)):
                s = d_sal.loc[mask, "salary"]
                if len(s) >= 5:
                    rows.append({"经验要求": label, "岗位数": int(len(s)), "中位薪资": int(s.median())})
            if rows:
                ex = pd.DataFrame(rows)
                fig = px.bar(ex, x="经验要求", y="中位薪资", text="中位薪资", color_discrete_sequence=["#1D1D1F"])
                fig.update_traces(textposition="outside", textfont=dict(size=10.5, color=MUTED), marker_line_width=0)
                fig.update_yaxes(tickprefix="$", tickformat=",.0f", title="中位年薪（USD）", range=[0, float(ex["中位薪资"].max()) * 1.2])
                fig.update_xaxes(title="")
                style_fig(fig, height=360)
                st.plotly_chart(fig, width="stretch")
                st.caption("样本量：" + "，".join(f"{r['经验要求']} {r['岗位数']}" for r in rows))
            else:
                st.info("经验分组样本不足")
            with st.expander("技能薪资溢价的口径"):
                st.markdown("同一岗位族内，比较「要求技能 S 的岗位」与「不要求技能 S 的岗位」的薪资中位数之差（两组各需 ≥ 30 条有薪资记录）。**溢价为正** 表示该技能在该岗位族与更高薪资相关，但不等于因果。")
    with st.container(border=True):
        sec_title("技能薪资溢价", "同岗位族内 · 两组各 ≥ 30 条有薪资记录")
        with st.spinner("计算技能溢价…"):
            prem = salary_tables(d, min_group=30)["skill_premium"]
        if prem is not None and len(prem):
            show = prem.head(30).copy()
            show["溢价 %"] = show["premium_pct"].astype(str) + "%"
            show = show.rename(columns={"role_family": "岗位族", "skill": "技能", "n_yes": "有技能", "n_no": "无技能",
                                        "median_yes": "有技能中位数", "median_no": "无技能中位数", "premium": "溢价（美元）"})
            st.dataframe(show[["岗位族", "技能", "有技能", "无技能", "有技能中位数", "无技能中位数", "溢价（美元）", "溢价 %"]],
                         width="stretch", hide_index=True)
            st.caption("按溢价百分比从高到低排序；仅统计当前筛选下满足样本量要求的组合。")
        else:
            st.info("当前筛选下没有同时满足两组各 ≥30 条的技能-岗位族组合")


# ---------------- 城市 ----------------
def page_city(df: pd.DataFrame):
    header("数据看板", "城市洞察", "不同城市的岗位数量、薪资水平与技能需求差异")
    guide("先看岗位数 Top 20 城市分布，再选择某个城市查看岗位数、薪资中位数与技能需求 Top 15。城市来自数据集 location 字段第一段（已过滤 United States / Remote 等非城市值）。")
    d = filter_panel(df)
    d = d[d["city_clean"] != ""]
    if len(d) == 0:
        st.warning("当前筛选没有带城市信息的岗位")
        return
    g = d.groupby("city_clean").agg(job_n=("job_id", "count"), salary_n=("salary", lambda s: int(s.notna().sum())),
                                    median_salary=("salary", "median")).reset_index()
    g = g.sort_values("job_n", ascending=False).head(20)
    with st.container(border=True):
        sec_title("岗位数 Top 20 城市", f"{len(d):,} 个带城市信息岗位")
        fig = px.bar(g, x="city_clean", y="job_n", text="job_n", color_discrete_sequence=[ACCENT])
        fig.update_traces(textposition="outside", textfont=dict(size=10.5, color=MUTED), marker_line_width=0)
        fig.update_yaxes(title="岗位数", range=[0, int(g["job_n"].max()) * 1.15])
        fig.update_xaxes(title="")
        style_fig(fig, height=360)
        st.plotly_chart(fig, width="stretch")
    cities = g["city_clean"].tolist()
    city = st.selectbox("选择城市查看详情", cities, key="city_detail_select")
    if city:
        cg = d[d["city_clean"] == city]
        with st.container(border=True):
            sec_title(city, "城市详情")
            c1, c2, c3 = st.columns(3)
            c1.metric("岗位数", f"{len(cg):,}")
            sal = cg["salary"].dropna()
            c2.metric("薪资中位数", f"${int(sal.median()):,}" if len(sal) >= 5 else "样本不足", help="仅统计带公开薪资的岗位")
            c3.metric("薪资样本", f"{len(sal):,}（覆盖率 {len(sal) / max(len(cg), 1) * 100:.0f}%）")
            Xc = skill_matrix(cg)
            if Xc.shape[1]:
                s = Xc.mean(axis=0).sort_values(ascending=False).head(15).reset_index()
                s.columns = ["技能", "岗位占比"]
                s["岗位占比"] = (s["岗位占比"] * 100).round(1)
                fig = px.bar(s.iloc[::-1], x="岗位占比", y="技能", orientation="h", text="岗位占比", color_discrete_sequence=[ACCENT])
                fig.update_traces(textposition="outside", textfont=dict(size=10.5, color=MUTED), marker_line_width=0)
                fig.update_xaxes(title="岗位占比（%）", range=[0, float(s["岗位占比"].max()) * 1.2])
                fig.update_layout(yaxis_title="", bargap=0.38)
                style_fig(fig, height=420)
                st.plotly_chart(fig, width="stretch")
                st.caption("该城市当前筛选下最常要求的技能。")


# ---------------- 抽取质量与成本 ----------------
def page_quality(df: pd.DataFrame):
    header("数据看板", "评测与成本", "200 条 gold 集评测、基线对比、5 组消融与推理耗时统计")
    guide("技能 P/R/F1 为集合级微平均（P = 抽对技能 / 抽取总数，R = 抽对技能 / 标准答案总数）；学历/城市/远程/年限为字段准确率。岗位族准确率低（0.325），分析层改用标题规则映射（0.650）。gold 集为 AI 辅助初标 + 统一口径校验（详见 README 与评测报告说明）。")
    with st.container(border=True):
        c1, c2, c3, c4 = st.columns(4)
        lat = df["latency_ms"].astype(float) / 1000 if "latency_ms" in df else pd.Series(dtype=float)
        c1.metric("平均延迟 / 条", f"{lat.mean():.2f}s" if len(lat) else "-", help="8 路并行下每条请求平均等待时间（全量 9,644 条 113.3 分钟，1.42 条/秒）")
        c2.metric("平均 prompt tokens", f"{df['prompt_tokens'].mean():.0f}" if "prompt_tokens" in df else "-")
        c3.metric("平均 completion tokens", f"{df['completion_tokens'].mean():.0f}" if "completion_tokens" in df else "-")
        c4.metric("JSON 成功率", f"{df['ok'].mean() * 100:.1f}%" if "ok" in df else "-")
    report = os.path.abspath(os.path.join(ROOT, "outputs", "evaluation_report.md"))
    if os.path.exists(report):
        with st.container(border=True):
            sec_title("评测与消融报告", "outputs/evaluation_report.md")
            st.markdown(open(report, encoding="utf-8").read())
    else:
        st.info("评测报告尚未生成（运行 `python scripts/run_eval.py --report`）")
    if len(lat):
        with st.container(border=True):
            sec_title("抽取延迟分布", "8 路并行 · 全量 9,644 条")
            fig = px.histogram(lat.clip(upper=lat.quantile(0.99)), nbins=40, labels={"value": "单条延迟（秒）", "count": "岗位数"}, color_discrete_sequence=[ACCENT])
            fig.update_traces(marker_line_width=0)
            fig.update_xaxes(title="单条延迟（秒）")
            fig.update_yaxes(title="岗位数")
            style_fig(fig, height=300)
            st.plotly_chart(fig, width="stretch")
            st.caption(f"中位延迟 {lat.median():.2f}s（8 路并发）；显存峰值 2971 MiB。")


def main():
    path = os.path.join(abspath(CFG["paths"]["processed"]), "jobs_extracted.parquet")
    if not os.path.exists(path):
        st.error(f"缺少抽取结果 {path}，请先运行 `python scripts/run_pipeline.py --stage extract`")
        return
    df = load_df(path)

    with st.sidebar:
        st.markdown('<div class="side-brand">招聘 JD 技能分析</div>', unsafe_allow_html=True)
        st.markdown('<div class="side-sub">大数据应用综合实习 II · Qwen3.5-0.8B + Chroma</div>', unsafe_allow_html=True)
        st.markdown('<div style="height:14px"></div>', unsafe_allow_html=True)
        sel = st.radio("导航", [x[0] for x in NAV], index=0, label_visibility="collapsed")
        page = dict(NAV)[sel]
        st.markdown('<div style="height:6px"></div>', unsafe_allow_html=True)
        st.caption("个性化查询 · 核心功能\n\n概览 / 技能需求 / 技能组合 / 薪资 / 城市 / 评测与成本 · 数据看板")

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
