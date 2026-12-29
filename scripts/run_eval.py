"""评测入口。

用法：
    python scripts/run_eval.py --make-template           # 生成人工标注模板 outputs/annotation_template.csv
    python scripts/run_eval.py --import-annotated outputs/annotation_template.csv
    python scripts/run_eval.py --report                  # 生成 outputs/evaluation_report.md（LLM vs 基线 + 错误分析）
    python scripts/run_eval.py --ablations               # 运行 5 组消融（需 GPU，gold 集上重跑）
    python scripts/run_eval.py --ablations --conditions full,no_schema --limit 100   # 部分消融/子集
"""
import argparse
import json
import os
import sys
import time

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.common import abspath, get_logger, load_config  # noqa: E402
from src.evaluate.ablation import run_ablations  # noqa: E402
from src.evaluate.baseline import baseline_predictions  # noqa: E402
from src.evaluate.gold import import_annotated, load_gold, make_template  # noqa: E402
from src.evaluate.metrics import errors_dataframe, evaluate, format_report_table, load_predictions  # noqa: E402

log = get_logger("eval")


def build_report(cfg: dict, pred_path: str, jobs_path: str) -> str:
    gold = load_gold(cfg)
    preds = load_predictions(abspath(pred_path))
    res_llm = evaluate(gold, preds)
    m_llm = res_llm.summary()

    rows: list[tuple[str, dict]] = [("LLM 抽取（默认配置）", m_llm)]

    # 基线
    m_base = None
    jobs_p = abspath(jobs_path)
    if os.path.exists(jobs_p):
        jobs = pd.read_parquet(jobs_p)
        jobs["job_id"] = jobs["job_id"].astype(str)
        jobs = jobs[jobs["job_id"].isin(gold.keys())]
        if len(jobs):
            base_preds = baseline_predictions(jobs)
            m_base = evaluate(gold, base_preds).summary()
            rows.append(("关键词+正则基线", m_base))
    else:
        log.warning("找不到评测原始数据 %s，跳过基线", jobs_p)

    outputs = abspath(cfg["paths"]["outputs"])
    os.makedirs(outputs, exist_ok=True)
    err_df = errors_dataframe(res_llm)
    err_path = os.path.join(outputs, "eval_errors.csv")
    err_df.to_csv(err_path, index=False, encoding="utf-8-sig")

    lines = []
    lines.append("# 抽取质量评测报告")
    lines.append("")
    lines.append(f"- 生成时间：{time.strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append(f"- gold 集：{len(gold)} 条；抽取结果：`{os.path.relpath(abspath(pred_path), ROOT)}`")
    ok_n = sum(1 for j in gold if preds.get(str(j), {}).get("ok"))
    lines.append(f"- gold 中抽取成功：{ok_n}/{len(gold)}（{ok_n / max(len(gold), 1) * 100:.1f}%）")
    lines.append("")
    lines.append("## 1. 总体指标（LLM vs 基线）")
    lines.append("")
    lines.append(format_report_table(rows))
    lines.append("")
    lines.append("说明：技能为集合级微平均 P/R/F1；字段准确率在 gold 非空样本上计算；min_experience_years 允许 ±1；")
    lines.append("hallucination_rate = 无原文依据技能数 / 抽取技能总数；quote_miss_rate = evidence 引文未能在原文逐字匹配的技能占比。")
    lines.append("")
    lines.append("## 2. 错误分析")
    lines.append("")
    lines.append(f"- 错误明细已写入 `outputs/eval_errors.csv`（{len(err_df)} 条含字段错误或技能差异）")
    lines.append(f"- 最常漏抽的技能 Top 15：{', '.join(f'{k}({v})' for k, v in res_llm.missed.most_common(15)) or '无'}")
    lines.append(f"- 最常多抽的技能 Top 15：{', '.join(f'{k}({v})' for k, v in res_llm.extra.most_common(15)) or '无'}")
    if len(err_df):
        lines.append("")
        lines.append("样例错误（前 10 条）：")
        lines.append("")
        lines.append("| job_id | 字段错误 | 漏抽技能 | 多抽技能 |")
        lines.append("|---|---|---|---|")
        for _, r in err_df.head(10).iterrows():
            lines.append(f"| {r['job_id']} | {str(r['field_errors'])[:120]} | {str(r['missed_skills'])[:80]} | {str(r['extra_skills'])[:80]} |")
    lines.append("")

    # 消融结果
    abl_json = os.path.join(outputs, "ablation_results.json")
    if os.path.exists(abl_json):
        with open(abl_json, encoding="utf-8") as fh:
            abl = json.load(fh)
        lines.append("## 3. 消融实验")
        lines.append("")
        lines.append(format_report_table([(f"{a['name']}（{a['desc']}）", a["metrics"]) for a in abl]))
        lines.append("")
    else:
        lines.append("## 3. 消融实验")
        lines.append("")
        lines.append("尚未运行（`python scripts/run_eval.py --ablations`）。")
        lines.append("")

    report_path = os.path.join(outputs, "evaluation_report.md")
    with open(report_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    log.info("评测报告已写出: %s", report_path)
    print("\n".join(lines))
    return report_path


def main():
    cfg = load_config()
    ap = argparse.ArgumentParser()
    ap.add_argument("--make-template", action="store_true")
    ap.add_argument("--import-annotated", default=None)
    ap.add_argument("--report", action="store_true")
    ap.add_argument("--ablations", action="store_true")
    ap.add_argument("--conditions", default=None, help="逗号分隔：full,no_schema,no_few_shot,thinking,full_skill_dict")
    ap.add_argument("--limit", type=int, default=0, help="消融子集条数（0=全部 gold）")
    ap.add_argument("--pred", default=os.path.join(cfg["paths"]["processed"], "jobs_extracted.parquet"))
    ap.add_argument("--jobs", default=os.path.join(cfg["paths"]["eval"], "jobs_eval.parquet"))
    args = ap.parse_args()

    if args.make_template:
        make_template(cfg)
    if args.import_annotated:
        import_annotated(args.import_annotated, cfg)
    if args.ablations:
        gold = load_gold(cfg)
        conds = [c.strip() for c in args.conditions.split(",")] if args.conditions else None
        run_ablations(cfg, gold, args.jobs, args.pred, limit=args.limit, conditions=conds)
    if args.report or not (args.make_template or args.import_annotated or args.ablations):
        build_report(cfg, args.pred, args.jobs)


if __name__ == "__main__":
    main()
