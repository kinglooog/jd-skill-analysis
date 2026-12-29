"""一键流水线：clean → sample → dedupe → extract → analyze。

用法：
    python scripts/run_pipeline.py                     # 全量：清洗 → 抽样 1 万 → 去重 → 抽取 → 分析
    python scripts/run_pipeline.py --stage clean       # 单步
    python scripts/run_pipeline.py --sample 500        # 小样本端到端冒烟（隔离目录，不覆盖主结果）
    python scripts/run_pipeline.py --stage extract --resume

阶段输出（默认路径）：
    data/processed/jobs_clean.parquet         清洗结果
    data/processed/jobs_sample.parquet        分层抽样 10,000 条（带 sample_weight）
    data/processed/dedupe.parquet             去重标注（is_representative / duplicate_of）
    data/processed/jobs_to_extract.parquet    去重后的代表记录（进入抽取）
    data/processed/extract_results.jsonl      抽取缓存（按 job_id 续跑）
    data/processed/jobs_extracted.parquet     抽取宽表
    outputs/cleaning_audit.csv / sampling_summary.csv / dedupe_audit.csv / extraction_cost.csv

`--sample N` 会把上面所有路径改到 data/processed/smoke{N}/、data/vectorstore_smoke{N}/、outputs/smoke{N}/，
并把抽样改为等比例分层，用于快速验证；不会覆盖全量结果。

说明：RAG 评测等阶段在 M9 实现后接入。
"""
import argparse
import copy
import os
import subprocess
import sys
import time

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.common import abspath, ensure_dirs, get_logger, load_config  # noqa: E402
from src.embed.dedupe import dedupe, save_outputs  # noqa: E402
from src.embed.encoder import encode_jobs  # noqa: E402
from src.embed.store import build_store  # noqa: E402
from src.ingest.clean import clean_postings  # noqa: E402
from src.ingest.download_data import load_postings  # noqa: E402
from src.ingest.sample import make_samples  # noqa: E402

log = get_logger("pipeline")


def smoke_cfg(cfg: dict, n: int) -> dict:
    """小样本模式：隔离目录 + 等比例分层（固定层配额只适用于全量 10k）。"""
    c = copy.deepcopy(cfg)
    tag = f"smoke{n}"
    c["paths"]["processed"] = f"data/processed/{tag}"
    c["paths"]["vectorstore"] = f"data/vectorstore_{tag}"
    c["paths"]["eval"] = f"data/eval/{tag}"
    c["paths"]["outputs"] = f"outputs/{tag}"
    c["data"]["sample_size"] = n
    c["data"]["eval_size"] = min(int(cfg["data"]["eval_size"]), max(10, n // 5))
    c["data"]["strata_fixed"] = {}
    return c


def stage_clean(cfg: dict) -> None:
    raw = load_postings(cfg["paths"]["raw_data"])
    log.info("[clean] 原始数据 %d 行 × %d 列", raw.shape[0], raw.shape[1])
    clean_df, audit = clean_postings(raw, cfg)
    out_dir = abspath(cfg["paths"]["outputs"])
    os.makedirs(out_dir, exist_ok=True)
    audit.to_csv(os.path.join(out_dir, "cleaning_audit.csv"), index=False, encoding="utf-8-sig")
    proc_dir = abspath(cfg["paths"]["processed"])
    os.makedirs(proc_dir, exist_ok=True)
    clean_df.to_parquet(os.path.join(proc_dir, "jobs_clean.parquet"), index=False)
    log.info("[clean] %d 条 → 写入 jobs_clean.parquet", len(clean_df))


def stage_sample(cfg: dict) -> None:
    clean_path = os.path.join(abspath(cfg["paths"]["processed"]), "jobs_clean.parquet")
    if not os.path.exists(clean_path):
        raise SystemExit(f"缺少 {clean_path}，请先运行 --stage clean")
    df = pd.read_parquet(clean_path)
    make_samples(cfg, df)


def stage_dedupe(cfg: dict) -> None:
    proc_dir = abspath(cfg["paths"]["processed"])
    sample_path = os.path.join(proc_dir, "jobs_sample.parquet")
    if not os.path.exists(sample_path):
        raise SystemExit(f"缺少 {sample_path}，请先运行 --stage sample")
    df = pd.read_parquet(sample_path)
    log.info("[dedupe] 读取样本 %d 条", len(df))
    vecs = encode_jobs(df, cfg)
    build_store(df, vecs, cfg, reset=True)
    out, audit, pairs = dedupe(df, vecs, float(cfg["dedupe"]["threshold"]))
    save_outputs(out, audit, pairs, cfg)
    print(audit.to_string(index=False))
    # 去重后的代表记录（进入抽取）
    reps = out.loc[out["is_representative"], ["job_id"]]
    to_extract = df.merge(reps, on="job_id", how="inner").reset_index(drop=True)
    to_extract.to_parquet(os.path.join(proc_dir, "jobs_to_extract.parquet"), index=False)
    log.info("[dedupe] 代表记录 %d 条 → jobs_to_extract.parquet", len(to_extract))


def stage_extract(cfg: dict, resume: bool = False) -> None:
    proc_dir = abspath(cfg["paths"]["processed"])
    out_dir = abspath(cfg["paths"]["outputs"])
    os.makedirs(out_dir, exist_ok=True)
    input_path = os.path.join(proc_dir, "jobs_to_extract.parquet")
    if not os.path.exists(input_path):
        input_path = os.path.join(proc_dir, "jobs_sample.parquet")
    if not os.path.exists(input_path):
        raise SystemExit(f"缺少 {input_path}，请先运行 --stage sample / dedupe")
    cmd = [
        sys.executable, "-m", "src.extract.run_extract",
        "--input", input_path,
        "--out", os.path.join(proc_dir, "extract_results.jsonl"),
        "--cost", os.path.join(out_dir, "extraction_cost.csv"),
        "--parquet-out", os.path.join(proc_dir, "jobs_extracted.parquet"),
        "--np", str(cfg["llm"]["n_parallel"]),
        "--concurrency", str(cfg["llm"]["client_concurrency"]),
    ]
    log.info("[extract] %s", " ".join(cmd[1:]))
    code = subprocess.run(cmd, cwd=ROOT).returncode
    if code != 0:
        raise SystemExit(f"抽取阶段失败（退出码 {code}）")


def stage_analyze(cfg: dict) -> None:
    proc_dir = abspath(cfg["paths"]["processed"])
    input_path = os.path.join(proc_dir, "jobs_extracted.parquet")
    if not os.path.exists(input_path):
        raise SystemExit(f"缺少 {input_path}，请先运行 --stage extract")
    cmd = [
        sys.executable, "-m", "src.analyze.run_analyze",
        "--input", input_path,
        "--outputs-dir", cfg["paths"]["outputs"],
    ]
    log.info("[analyze] %s", " ".join(cmd[1:]))
    code = subprocess.run(cmd, cwd=ROOT).returncode
    if code != 0:
        raise SystemExit(f"分析阶段失败（退出码 {code}）")


def main():
    ap = argparse.ArgumentParser(description="一键流水线：clean → sample → dedupe → extract → analyze")
    ap.add_argument("--stage", choices=["all", "clean", "sample", "dedupe", "extract", "analyze"], default="all")
    ap.add_argument("--sample", type=int, default=0, help="小样本条数（隔离目录冒烟测试，如 500）")
    ap.add_argument("--skip-existing", action="store_true", help="已有输出则跳过 clean/sample/dedupe")
    ap.add_argument("--resume", action="store_true", help="抽取阶段断点续跑（默认缓存已开启）")
    args = ap.parse_args()

    cfg = load_config()
    if args.sample:
        cfg = smoke_cfg(cfg, args.sample)
        log.info("小样本模式：N=%d，输出目录 %s", args.sample, cfg["paths"]["outputs"])
    ensure_dirs(cfg)
    t0 = time.time()
    stages = ["clean", "sample", "dedupe", "extract", "analyze"] if args.stage == "all" else [args.stage]
    for st in stages:
        ts = time.time()
        log.info("===== 阶段 %s 开始 =====", st)
        if st == "clean":
            target = os.path.join(abspath(cfg["paths"]["processed"]), "jobs_clean.parquet")
            if args.skip_existing and os.path.exists(target):
                log.info("[clean] 已存在，跳过")
            else:
                stage_clean(cfg)
        elif st == "sample":
            target = os.path.join(abspath(cfg["paths"]["processed"]), "jobs_sample.parquet")
            if args.skip_existing and os.path.exists(target):
                log.info("[sample] 已存在，跳过")
            else:
                stage_sample(cfg)
        elif st == "dedupe":
            target = os.path.join(abspath(cfg["paths"]["processed"]), "jobs_to_extract.parquet")
            if args.skip_existing and os.path.exists(target):
                log.info("[dedupe] 已存在，跳过")
            else:
                stage_dedupe(cfg)
        elif st == "extract":
            stage_extract(cfg, resume=args.resume)
        elif st == "analyze":
            target = os.path.join(abspath(cfg["paths"]["outputs"]), "tables", "skill_top.csv")
            if args.skip_existing and os.path.exists(target):
                log.info("[analyze] 已存在，跳过")
            else:
                stage_analyze(cfg)
        log.info("===== 阶段 %s 完成（%.1f 秒）=====", st, time.time() - ts)
    log.info("流水线完成，总耗时 %.1f 分钟", (time.time() - t0) / 60)


if __name__ == "__main__":
    main()
