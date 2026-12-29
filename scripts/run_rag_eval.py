"""RAG 个性化建议评测：50 个模拟画像，统计引用有效率 / 事实一致率 / 回退率 / 耗时，
并做"有检索上下文（RAG） vs 无上下文直接给建议"的消融。

用法：
    python scripts/run_rag_eval.py                 # 默认 50 个画像 + 消融
    python scripts/run_rag_eval.py --limit 10      # 先小规模试跑
    python scripts/run_rag_eval.py --skip-naive    # 不做无上下文消融
"""
import argparse
import json
import os
import random
import re
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.common import abspath, get_logger, load_config  # noqa: E402
from src.analyze.common import load_extracted, skill_matrix  # noqa: E402
from src.extract.server import LlamaServer  # noqa: E402
from src.extract.skills_dict import SKILL_NAMES, keyword_hits  # noqa: E402
from src.rag.context import build_context  # noqa: E402
from src.rag.generate import generate_advice, generate_naive_advice  # noqa: E402
from src.rag.validate import validate_advice  # noqa: E402
from app.personalize import run_query  # noqa: E402

log = get_logger("rag_eval")
ROLES = ["Data Analytics / BI", "Software Engineering", "Data Engineering", "Data Science / ML", "Marketing / Sales / Finance"]


def fact_errors_only(errors: list[str]) -> list[str]:
    """去掉引用类错误，只保留技能/薪资事实错误。"""
    return [e for e in errors if not any(k in e for k in ("cited", "citation", "similar jobs"))]


def build_profiles(df, n: int = 50, seed: int = 42) -> list[dict]:
    rng = random.Random(seed)
    X = skill_matrix(df)
    top_skills = X.mean(axis=0).sort_values(ascending=False).head(40).index.tolist()
    cities = df["city_clean"].replace("", None).dropna().value_counts().head(15).index.tolist()
    profiles = []
    for i in range(n):
        role = rng.choice(ROLES)
        city = rng.choice(cities) if rng.random() < 0.7 else None
        education = rng.choice(["bachelor", "bachelor", "master", None])
        years = rng.choice([0, 1, 2, 3, 5, None])
        skills = rng.sample(top_skills, rng.choice([2, 3, 3, 4]))
        profiles.append({"id": i, "role_family": role, "city": city, "education": education,
                         "years": years, "user_skills": skills})
    return profiles


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=50)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--skip-naive", action="store_true")
    ap.add_argument("--input", default=None)
    args = ap.parse_args()

    cfg = load_config()
    df = load_extracted(cfg, args.input)
    profiles = build_profiles(df, args.limit, args.seed)
    out_dir = abspath(cfg["paths"]["outputs"])
    os.makedirs(out_dir, exist_ok=True)

    # 一次启动 RAG llama-server（8081 端口，单槽位 4096），全部画像复用
    port = int(cfg["llm"].get("rag_port", 8081))
    server = LlamaServer(cfg, n_parallel=1, port=port, ctx_size=4096)
    base_url = server.start()
    details = []
    try:
        for idx, prof in enumerate(profiles, 1):
            t0 = time.time()
            res = run_query(df, cfg, role_family=prof["role_family"], city=prof["city"], education=prof["education"],
                            years=prof["years"], user_skills=prof["user_skills"], with_advice=False)
            stats, similar = res["stats"], res["similar_jds"]
            info = build_context(prof, stats, similar)
            adv = generate_advice(prof, stats, similar, cfg, base_url=base_url)
            row = {"profile": prof, "n_jobs": res["n_jobs"], "relax_notes": res["relax_notes"],
                   "stats": {"top_skills": stats["top_skills"][:5], "gap": stats["gap"][:5], "salary": stats["salary"],
                             "n_similar": len(similar)},
                   "rag": {"advice": adv.get("advice"), "focus_skills": adv.get("focus_skills"), "cited": adv.get("cited"),
                           "source": adv.get("source"), "latency_s": adv.get("latency_s"), "errors": adv.get("errors")},
                   "rag_fact_ok": len(fact_errors_only(adv.get("errors") or [])) == 0 and adv.get("source") == "rag",
                   "rag_quote_ok": adv.get("source") == "rag"}
            if not args.skip_naive:
                naive = generate_naive_advice(prof, base_url, list(SKILL_NAMES))
                ok, errs = validate_advice({"advice": naive.get("advice", ""), "focus_skills": naive.get("focus_skills", []), "cited": []}, info)
                row["naive"] = {"advice": naive.get("advice"), "focus_skills": naive.get("focus_skills"),
                                "latency_s": naive.get("latency_s"), "errors": errs}
                row["naive_fact_ok"] = len(fact_errors_only(errs)) == 0 and len(naive.get("advice", "")) > 0
            details.append(row)
            if idx % 10 == 0 or idx == len(profiles):
                log.info("进度 %d/%d", idx, len(profiles))
    finally:
        server.stop()

    # 汇总
    n = len(details)
    rag = [d["rag"] for d in details]
    rag_ok = [d["rag_fact_ok"] for d in details]
    rag_src = [d for d in details if d["rag"]["source"] == "rag"]
    fallback_n = sum(1 for d in details if d["rag"]["source"] != "rag")
    lat = [d["rag"]["latency_s"] for d in rag_src if d["rag"]["latency_s"] is not None]
    summary = {
        "n_profiles": n,
        "rag_success": len(rag_src),
        "fallback_rate": round(fallback_n / n, 3) if n else 0,
        "rag_fact_consistent_rate": round(sum(rag_ok) / max(n, 1), 3),
        "rag_citation_valid_rate": round(len(rag_src) / max(n, 1), 3),
        "rag_avg_latency_s": round(sum(lat) / len(lat), 2) if lat else None,
    }
    if not args.skip_naive:
        naive_ok = [d["naive_fact_ok"] for d in details]
        summary["naive_fact_consistent_rate"] = round(sum(naive_ok) / max(n, 1), 3)
        naive_errs = sum(len(fact_errors_only(d["naive"].get("errors") or [])) for d in details)
        rag_errs = sum(len(fact_errors_only(d["rag"].get("errors") or [])) for d in details)
        summary["naive_fact_error_total"] = naive_errs
        summary["rag_fact_error_total"] = rag_errs

    lines = ["# RAG 个性化建议评测报告", "",
             f"- 生成时间：{time.strftime('%Y-%m-%d %H:%M:%S')}",
             f"- 模拟画像数：{n}", f"- 模型：Qwen3.5-0.8B Q8_0（本地 GPU，独立 8081 端口）", "",
             "## 1. 总体指标", "",
             "| 指标 | RAG（有检索上下文） | 无上下文直接建议（消融） |", "|---|---|---|",
             f"| 事实一致率（技能/薪资均在上下文内） | {summary['rag_fact_consistent_rate']:.1%} | {summary.get('naive_fact_consistent_rate', float('nan')):.1%} |",
             f"| 引用有效率（引用的 [Jk] 均真实存在） | {summary['rag_citation_valid_rate']:.1%} | - |",
             f"| 回退率（校验失败改用模板） | {summary['fallback_rate']:.1%} | - |",
             f"| 平均生成耗时 | {summary['rag_avg_latency_s'] or '-'} s | - |", "",
             "说明：事实一致率 = 建议文本中提到的技能词都属于上下文允许集合（高频技能 ∪ 缺口 ∪ 已有技能）、且薪资数字与统计参考一致；"
             "引用有效率 = 模型成功产出通过校验的 RAG 建议（引用编号在 Top-5 相似岗位内）。", "",
             "## 2. 样例（前 3 个画像）", ""]
    for d in details[:3]:
        p = d["profile"]
        lines.append(f"- 画像：{p['role_family']}｜城市={p['city']}｜学历={p['education']}｜年限={p['years']}｜已有技能={', '.join(p['user_skills'])}（匹配 {d['n_jobs']} 条）")
        lines.append(f"  - RAG 建议（{d['rag']['source']}，{d['rag']['latency_s']}s）：{d['rag']['advice']}")
        if "naive" in d:
            lines.append(f"  - 无上下文建议：{d['naive']['advice']}")
    lines += ["", "## 3. 失败/回退案例", ""]
    bad = [d for d in details if d["rag"]["source"] != "rag"]
    if bad:
        for d in bad[:10]:
            lines.append(f"- {d['profile']['role_family']} / {d['profile']['city']}：{'; '.join(d['rag']['errors'] or [])[:200]}")
    else:
        lines.append("- 无回退，全部画像生成成功")
    report_path = os.path.join(out_dir, "rag_eval_report.md")
    with open(report_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    with open(os.path.join(out_dir, "rag_eval_details.jsonl"), "w", encoding="utf-8") as fh:
        for d in details:
            fh.write(json.dumps(d, ensure_ascii=False) + "\n")
    with open(os.path.join(out_dir, "rag_eval_summary.json"), "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)
    log.info("RAG 评测完成：%s", json.dumps(summary, ensure_ascii=False))
    print("\n".join(lines[:20]))


if __name__ == "__main__":
    main()
