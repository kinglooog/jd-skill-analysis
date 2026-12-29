"""消融实验：在同一 gold 集上用不同抽取配置重跑，比较指标。

配置（相对默认 full：candidates 技能模式 + 约束解码 + few-shot + 关思考）：
  full            默认配置
  no_schema       关闭 JSON Schema 约束解码
  no_few_shot     不用 few-shot 示例
  thinking        开启思考模式
  full_skill_dict 技能改为完整词典开放列举（--skills-mode full）
"""
import json
import os
import subprocess
import sys
import time

import pandas as pd

from ..common import abspath, get_logger
from .metrics import evaluate, load_predictions

log = get_logger(__name__)
ROOT = abspath(".")

ABLATIONS: list[tuple[str, list[str], str]] = [
    ("full", [], "默认：候选技能+约束解码+few-shot+关思考"),
    ("no_schema", ["--no-schema"], "关闭 JSON Schema 约束解码"),
    ("no_few_shot", ["--no-few-shot"], "去掉 few-shot 示例"),
    ("thinking", ["--thinking"], "开启思考模式"),
    ("full_skill_dict", ["--skills-mode", "full"], "完整技能词典开放列举"),
]


def prepare_subset(jobs_path: str, gold: dict, out_path: str) -> str:
    df = pd.read_parquet(abspath(jobs_path))
    df["job_id"] = df["job_id"].astype(str)
    sub = df[df["job_id"].isin(set(map(str, gold.keys())))].reset_index(drop=True)
    os.makedirs(os.path.dirname(abspath(out_path)), exist_ok=True)
    sub.to_parquet(abspath(out_path), index=False)
    log.info("消融输入子集 %d 条 → %s", len(sub), out_path)
    return abspath(out_path)


def run_ablations(cfg: dict, gold: dict, jobs_path: str, preds_path: str, limit: int = 0,
                  conditions: list[str] | None = None, skip_existing: bool = True) -> list[dict]:
    """逐个条件调用 run_extract，返回 [{name, desc, metrics}]，并写 outputs/ablation_results.json。"""
    processed = abspath(cfg["paths"]["processed"])
    out_dir = os.path.join(processed, "ablation")
    outputs_dir = abspath(cfg["paths"]["outputs"])
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(outputs_dir, exist_ok=True)

    subset = prepare_subset(jobs_path, gold, os.path.join(out_dir, "eval_subset.parquet"))
    if limit:
        sub = pd.read_parquet(subset).head(limit)
        subset = os.path.join(out_dir, f"eval_subset_{limit}.parquet")
        sub.to_parquet(subset, index=False)

    results = []
    for name, flags, desc in ABLATIONS:
        if conditions and name not in conditions:
            continue
        out_jsonl = os.path.join(out_dir, f"{name}.jsonl")
        out_parquet = os.path.join(out_dir, f"{name}.parquet")
        cost_csv = os.path.join(outputs_dir, f"ablation_{name}_cost.csv")
        if skip_existing and os.path.exists(out_parquet) and os.path.getsize(out_parquet) > 0:
            log.info("[ablation] %s 已存在，跳过抽取直接评测", name)
        else:
            cmd = [sys.executable, "-m", "src.extract.run_extract",
                   "--input", subset, "--out", out_jsonl, "--cost", cost_csv, "--parquet-out", out_parquet,
                   "--np", str(cfg["llm"]["n_parallel"]), "--concurrency", str(cfg["llm"]["client_concurrency"])] + flags
            log.info("[ablation] 运行 %s: %s", name, " ".join(flags) or "(默认)")
            t0 = time.time()
            code = subprocess.run(cmd, cwd=ROOT).returncode
            if code != 0:
                log.warning("[ablation] %s 抽取失败（退出码 %s），跳过", name, code)
                continue
            log.info("[ablation] %s 完成，%.1f 分钟", name, (time.time() - t0) / 60)
        preds = load_predictions(out_parquet)
        m = evaluate(gold, preds).summary()
        results.append({"name": name, "desc": desc, "metrics": m})
        print(f"  {name:16s} F1={m['skill_F1']:.3f} P={m['skill_P']:.3f} R={m['skill_R']:.3f} halluc={m['hallucination_rate']:.3f}")

    # 附带默认配置（全量抽取结果）便于对比
    full_preds = load_predictions(abspath(preds_path))
    base_m = evaluate(gold, full_preds).summary()
    results.append({"name": "extractor_full_run", "desc": "全量抽取结果（默认配置）", "metrics": base_m})

    out_json = os.path.join(outputs_dir, "ablation_results.json")
    with open(out_json, "w", encoding="utf-8") as fh:
        json.dump(results, fh, ensure_ascii=False, indent=2)
    log.info("消融结果写入 %s", out_json)
    return results
