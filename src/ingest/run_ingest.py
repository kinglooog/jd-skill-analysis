"""数据层入口。

用法：
    python -m src.ingest.run_ingest                 # 清洗 + 审计 + 抽样（全流程）
    python -m src.ingest.run_ingest --step clean    # 只清洗
    python -m src.ingest.run_ingest --step sample   # 只抽样（读已有 jobs_clean.parquet）
    python -m src.ingest.run_ingest --limit 5000    # 只读前 N 行（调试）
"""
import argparse
import os

import pandas as pd

from ..common import abspath, ensure_dirs, get_logger, load_config
from .clean import clean_postings
from .download_data import load_postings
from .sample import make_samples

log = get_logger(__name__)


def main():
    cfg = load_config()
    ensure_dirs(cfg)
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", choices=["all", "clean", "sample"], default="all")
    ap.add_argument("--limit", type=int, default=0, help="只读前 N 行（调试）")
    args = ap.parse_args()

    clean_path = os.path.join(abspath(cfg["paths"]["processed"]), "jobs_clean.parquet")
    if args.step in ("all", "clean"):
        raw = load_postings(cfg["paths"]["raw_data"], nrows=args.limit or None)
        log.info("原始数据 %d 行 × %d 列", raw.shape[0], raw.shape[1])
        clean_df, audit = clean_postings(raw, cfg)
        audit_path = os.path.join(cfg["paths"]["outputs"], "cleaning_audit.csv")
        os.makedirs(os.path.dirname(abspath(audit_path)), exist_ok=True)
        audit.to_csv(abspath(audit_path), index=False, encoding="utf-8-sig")
        print(audit.to_string(index=False))
        print("\n岗位族分布（规则）:\n", clean_df["role_family_rule"].value_counts().to_string())
        print("\n薪资覆盖率: {:.1%}  远程标记覆盖率: {:.1%}".format(
            clean_df["normalized_salary"].notna().mean(), clean_df["remote_allowed"].notna().mean()))
        os.makedirs(os.path.dirname(clean_path), exist_ok=True)
        clean_df.to_parquet(clean_path, index=False)
        log.info("清洗结果写入 %s", clean_path)
    if args.step in ("all", "sample"):
        df = pd.read_parquet(clean_path)
        make_samples(cfg, df)


if __name__ == "__main__":
    main()
