"""批量抽取入口。

用法：
    python -m src.extract.run_extract --synthetic 20                # 合成 JD 冒烟测试
    python -m src.extract.run_extract --input data/processed/jobs_sample.parquet --limit 500
    python -m src.extract.run_extract --input data/processed/jobs_sample.parquet   # 全量

结果追加写入 JSONL（按 job_id 缓存，支持断点续跑），并输出耗时/显存汇总。
"""
import argparse
import json
import os
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd

from ..common import abspath, ensure_dirs, get_logger, load_config
from .client import ExtractClient
from .postprocess import finalize_record, records_to_rows
from .server import LlamaServer
from .synthetic import make_jds

log = get_logger(__name__)


class VramSampler:
    def __init__(self):
        self.stop = threading.Event()
        self.samples: list[int] = []
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self.stop.is_set():
            try:
                out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                                     capture_output=True, text=True, timeout=5).stdout.strip()
                self.samples.append(int(out.splitlines()[0]))
            except Exception:  # noqa: BLE001
                pass
            self.stop.wait(1.0)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join(timeout=5)


def load_jobs(args) -> list[dict]:
    if args.synthetic:
        return make_jds(args.synthetic)
    df = pd.read_parquet(abspath(args.input))
    df = df.rename(columns={"description_clean": "description"})
    need = {"job_id", "title", "description"}
    missing = need - set(df.columns)
    if missing:
        raise SystemExit(f"输入缺少列: {missing}")
    for col in ("location", "remote_allowed"):
        if col not in df.columns:
            df[col] = None
    df = df.dropna(subset=["description"])
    if args.limit:
        df = df.head(args.limit)
    df["job_id"] = df["job_id"].astype(str)
    return df[["job_id", "title", "location", "remote_allowed", "description"]].to_dict("records")


def load_done_ids(path: str) -> set[str]:
    done = set()
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if rec.get("ok"):
                    done.add(str(rec["job_id"]))
    return done


def main():
    cfg = load_config()
    ensure_dirs(cfg)
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=None, help="jobs parquet（含 job_id,title,description[,location]）")
    ap.add_argument("--synthetic", type=int, default=0, help="生成 N 条合成 JD 做冒烟测试")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default=os.path.join(cfg["paths"]["processed"], "extract_results.jsonl"))
    ap.add_argument("--cost", default=os.path.join(cfg["paths"]["outputs"], "extraction_cost.csv"))
    ap.add_argument("--parquet-out", default=None, help="可选：同时输出宽表 parquet")
    ap.add_argument("--np", type=int, default=int(cfg["llm"]["n_parallel"]))
    ap.add_argument("--concurrency", type=int, default=int(cfg["llm"]["client_concurrency"]))
    ap.add_argument("--few-shot", dest="few_shot", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--no-schema", action="store_true", help="关闭约束解码（消融用）")
    ap.add_argument("--thinking", action="store_true", help="开启思考模式（消融用）")
    ap.add_argument("--skills-mode", choices=["candidates", "full"], default="candidates",
                    help="candidates=关键词候选+受限选择（默认）；full=完整词典开放列举（消融对照）")
    ap.add_argument("--max-skills", type=int, default=int(cfg["llm"].get("max_skills", 15)), help="每条最多抽取的技能数")
    ap.add_argument("--cpu", action="store_true")
    args = ap.parse_args()

    jobs = load_jobs(args)
    done = load_done_ids(args.out) if not args.synthetic else set()
    todo = [j for j in jobs if str(j["job_id"]) not in done]
    log.info("共 %d 条，已完成 %d 条，待抽取 %d 条（skills_mode=%s, few_shot=%s, schema=%s）",
             len(jobs), len(done), len(todo), args.skills_mode, args.few_shot, not args.no_schema)

    results: list[dict] = []
    lock = threading.Lock()
    t_start = time.time()
    out_path = abspath(args.out)
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    vram_samples: list[int] = []

    if todo:
        server = LlamaServer(cfg, n_parallel=args.np, use_gpu=False if args.cpu else None)
        with server as base_url, VramSampler() as vram:
            client = ExtractClient(base_url, thinking=args.thinking, few_shot=args.few_shot, use_schema=not args.no_schema,
                                   skills_mode=args.skills_mode, max_skills=args.max_skills, max_tokens=int(cfg["llm"]["max_tokens"]),
                                   max_retries=int(cfg["llm"]["max_retries"]))
            with open(out_path, "a", encoding="utf-8") as fh, ThreadPoolExecutor(max_workers=args.concurrency) as ex:
                futs = {ex.submit(client.extract, job): job for job in todo}
                for i, fut in enumerate(as_completed(futs), 1):
                    job = futs[fut]
                    rec = fut.result()
                    with lock:
                        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                        fh.flush()
                        if args.synthetic:
                            results.append(finalize_record(rec, job))
                    if i % 20 == 0 or i == len(todo):
                        el = time.time() - t_start
                        log.info("进度 %d/%d  %.2f 条/s  预计剩余 %.1f 分钟", i, len(todo), i / max(el, 1e-6), (len(todo) - i) / max(i / el, 1e-6) / 60)
            vram_samples = vram.samples

    # 统一从 JSONL 原始记录重建结果（只后处理一次）；同一 job_id 保留最后一条 ok 记录
    if not args.synthetic:
        raw_by_id: dict[str, dict] = {}
        if os.path.exists(out_path):
            with open(out_path, encoding="utf-8") as fh:
                for line in fh:
                    try:
                        r = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if r.get("ok"):
                        raw_by_id[str(r["job_id"])] = r
        job_by_id = {str(j["job_id"]): j for j in jobs}
        results = [finalize_record(r, job_by_id.get(jid, {})) for jid, r in raw_by_id.items() if jid in job_by_id]

    rows = records_to_rows(results)
    df = pd.DataFrame(rows)
    if len(df) and not args.synthetic and args.input:
        # 合并岗位元数据（标题、岗位族规则、薪资、抽样权重等），方便后续分析与看板
        meta = pd.read_parquet(abspath(args.input))
        cols = [c for c in ["job_id", "title", "company_name", "location", "city_raw", "state_or_country",
                            "role_family_rule", "seniority_title", "formatted_work_type", "remote_allowed",
                            "min_salary", "med_salary", "max_salary", "pay_period", "normalized_salary",
                            "posting_date", "sample_weight", "desc_len", "skills_desc"] if c in meta.columns]
        meta = meta[cols].copy()
        meta["job_id"] = meta["job_id"].astype(str)
        df = df.merge(meta, on="job_id", how="left")
    total_min = (time.time() - t_start) / 60
    ok_rate = (df["ok"].mean() * 100) if len(df) else 0
    print(f"\n==== 抽取汇总 ====")
    print(f"记录数: {len(df)}  成功率: {ok_rate:.1f}%  本轮耗时: {total_min:.1f} 分钟")
    if len(df):
        print(f"平均耗时/条: {df['latency_ms'].mean() / 1000:.2f}s  p50: {df['latency_ms'].median() / 1000:.2f}s  "
              f"平均 token: prompt {df['prompt_tokens'].mean():.0f} / completion {df['completion_tokens'].mean():.0f}")
        print(f"无依据技能率: {df['unsupported_skills'].str.len().gt(0).mean() * 100:.1f}%（按条计）")
    if vram_samples:
        print(f"显存峰值: {max(vram_samples)} MiB")
    cost_path = abspath(args.cost)
    os.makedirs(os.path.dirname(cost_path), exist_ok=True)
    df.drop(columns=["evidence"], errors="ignore").to_csv(cost_path, index=False, encoding="utf-8-sig")
    if args.parquet_out:
        df.to_parquet(abspath(args.parquet_out), index=False)
        print(f"宽表已写入 {args.parquet_out}")
    print(f"成本表: {cost_path}")


if __name__ == "__main__":
    main()
