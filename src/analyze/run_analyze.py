"""分析层入口。

用法：
    python -m src.analyze.run_analyze                     # 默认读 data/processed/jobs_extracted.parquet
    python -m src.analyze.run_analyze --input path/to/jobs_extracted.parquet --outputs-dir outputs
输出：
    outputs/tables/*.csv
    outputs/figures/fig_*.png, fig_cooccur_network.html
    outputs/tables/analysis_summary.md
"""
import argparse
import copy
import os
import time

import pandas as pd

from ..common import abspath, get_logger, load_config
from .cooccur import cooccurrence_tables
from .common import load_extracted, save_table
from .figures import make_figures
from .geo import city_tables
from .salary import salary_tables
from .skills import skill_tables

log = get_logger(__name__)


def write_summary(df, tables, cfg) -> str:
    out_dir = os.path.join(abspath(cfg["paths"]["outputs"]), "tables")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "analysis_summary.md")
    raw_n = int(df["salary_raw"].notna().sum()) if "salary_raw" in df else 0
    dropped_n = raw_n - int(df["salary"].notna().sum())
    lines = ["# 分析结果摘要", "", f"- 生成时间：{time.strftime('%Y-%m-%d %H:%M:%S')}",
             f"- 岗位数：{len(df)}（抽取成功 {int(df['ok'].sum()) if 'ok' in df else len(df)}）",
             f"- 平均每条技能数：{df['n_skills'].mean():.2f}" if "n_skills" in df else "",
             f"- 薪资覆盖率（清洗后）：{df['salary'].notna().mean():.1%}（原始 {raw_n} 条 → 清洗后 {int(df['salary'].notna().sum())} 条，剔除异常 {dropped_n} 条：<1 万或 >100 万美元/年）", "",
             "## 岗位族分布（规则映射）", "", "| 岗位族 | 岗位数 | 占比 |", "|---|---|---|"]
    vc = df["role_family_rule"].value_counts()
    for r, n in vc.items():
        lines.append(f"| {r} | {n} | {n / len(df) * 100:.1f}% |")
    lines += ["", "## 技能需求 Top 20（抽样权重还原）", ""]
    top = tables.get("skill_top")
    if top is not None and len(top):
        lines += ["| 排名 | 技能 | 加权占比 | JD 数 |", "|---|---|---|---|"]
        for _, r in top.head(20).iterrows():
            lines.append(f"| {int(r['rank'])} | {r['skill']} | {r['weighted_share'] * 100:.1f}% | {int(r['jd_count'])} |")
    lines += ["", "## 技能组合 Top 15（按 lift，support ≥ 1%）", ""]
    pairs = tables.get("skill_pairs")
    if pairs is not None and len(pairs):
        lines += ["| 技能 A | 技能 B | 支持度 | lift | JD 数 |", "|---|---|---|---|---|"]
        for _, r in pairs.sort_values("lift", ascending=False).head(15).iterrows():
            lines.append(f"| {r['skill_a']} | {r['skill_b']} | {r['support'] * 100:.1f}% | {r['lift']:.2f} | {int(r['jd_count'])} |")
    lines += ["", "## 薪资概览（仅含有薪资字段的岗位）", "", "| 岗位族 | 有薪资样本 | 中位数 | P25 | P75 | 覆盖率 |", "|---|---|---|---|---|---|"]
    by_role = tables.get("salary_by_role")
    if by_role is not None and len(by_role):
        for _, r in by_role.iterrows():
            if int(r["salary_n"]) < 10:
                continue
            lines.append(f"| {r['role_family']} | {int(r['salary_n'])} | ${int(r['median']):,} | ${int(r['p25']):,} | ${int(r['p75']):,} | {r['salary_coverage'] * 100:.1f}% |")
    prem = tables.get("skill_premium")
    if prem is not None and len(prem):
        lines += ["", "## 技能薪资溢价 Top 10（同岗位族内，两组各≥30）", "", "| 岗位族 | 技能 | 有技能中位数 | 无技能中位数 | 溢价 | 溢价% |", "|---|---|---|---|---|---|"]
        for _, r in prem.head(10).iterrows():
            lines.append(f"| {r['role_family']} | {r['skill']} | ${int(r['median_yes']):,} | ${int(r['median_no']):,} | ${int(r['premium']):,} | {r['premium_pct']}% |")
    cs = tables.get("city_summary")
    if cs is not None and len(cs):
        lines += ["", "## 城市岗位数 Top 10", "", "| 城市 | 岗位数 | 薪资样本 | 中位薪资 |", "|---|---|---|---|"]
        for _, r in cs.head(10).iterrows():
            med = "-" if pd.isna(r["median_salary"]) else f"${int(r['median_salary']):,}"
            lines.append(f"| {r['city']} | {int(r['job_n'])} | {int(r['salary_n'])} | {med} |")
    lines += ["", "## 生成文件", "- 表格：`outputs/tables/*.csv`", "- 图表：`outputs/figures/fig_*.png`、`fig_cooccur_network.html`", ""]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    log.info("摘要写出 %s", path)
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=None)
    ap.add_argument("--outputs-dir", default=None)
    args = ap.parse_args()
    cfg = load_config()
    if args.outputs_dir:
        cfg = copy.deepcopy(cfg)
        cfg["paths"]["outputs"] = args.outputs_dir
    df = load_extracted(cfg, args.input)
    log.info("分析输入：%d 条，技能覆盖 %d 种", len(df), df["skills_list"].map(len).gt(0).sum())

    tables: dict[str, pd.DataFrame] = {}
    tables.update(skill_tables(df, top=30))
    tables.update(cooccurrence_tables(df, min_support=0.01))
    tables.update(salary_tables(df, min_group=30))
    tables.update(city_tables(df))

    for name, t in tables.items():
        if t is not None and len(t):
            save_table(t, cfg, f"{name}.csv")
        else:
            log.warning("表 %s 为空，跳过写出", name)

    figs = make_figures(df, tables, cfg)
    write_summary(df, tables, cfg)
    print("\n==== 分析完成 ====")
    print("表:", ", ".join(f"{k}({len(v)})" for k, v in tables.items() if v is not None and len(v)))
    print("图:", ", ".join(sorted(figs)))


if __name__ == "__main__":
    main()
