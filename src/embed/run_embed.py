"""向量层入口。

用法：
    python -m src.embed.run_embed                      # 编码 + 建库 + 去重（1 万条样本）
    python -m src.embed.run_embed --step encode        # 只编码
    python -m src.embed.run_embed --step store         # 只建库（读缓存向量）
    python -m src.embed.run_embed --step dedupe --threshold 0.95
    python -m src.embed.run_embed --limit 500          # 小样本调试
"""
import argparse
import os

import numpy as np
import pandas as pd

from ..common import abspath, ensure_dirs, get_logger, load_config
from .dedupe import dedupe, save_outputs
from .encoder import encode_jobs
from .retrieval import build_where, profile_text, search_similar
from .store import build_store, get_collection

log = get_logger(__name__)


def load_sample(cfg: dict, limit: int = 0) -> pd.DataFrame:
    df = pd.read_parquet(abspath(os.path.join(cfg["paths"]["processed"], "jobs_sample.parquet")))
    return df.head(limit) if limit else df


def main():
    cfg = load_config()
    ensure_dirs(cfg)
    ap = argparse.ArgumentParser()
    ap.add_argument("--step", choices=["all", "encode", "store", "dedupe", "search"], default="all")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--threshold", type=float, default=float(cfg["dedupe"]["threshold"]))
    ap.add_argument("--query", default="Data Analyst in New York with SQL, Tableau and Python")
    args = ap.parse_args()

    df = load_sample(cfg, args.limit)
    vecs = encode_jobs(df, cfg)

    if args.step in ("all", "store"):
        build_store(df, vecs, cfg, reset=True)
    if args.step in ("all", "dedupe"):
        out, audit, pairs = dedupe(df, vecs, args.threshold)
        paths = save_outputs(out, audit, pairs, cfg)
        print(audit.to_string(index=False))
        print("\n簇大小分布:\n", out[out["is_representative"]]["cluster_size"].value_counts().sort_index().to_string())
        print("\n相似对样例（阈值附近）:\n", pairs.iloc[:10].to_string(index=False))
        print(f"\n去重标注: {paths['labels']}")
    if args.step in ("all", "search"):
        _, col = get_collection(cfg)
        where = build_where(role_family="Data Analytics / BI", city="New York")
        res = search_similar(col, cfg, profile_text("Data Analytics / BI", "New York", "bachelor", 1, ["SQL", "Tableau", "Python"]), k=5, where=where)
        print("\n检索测试（Data Analytics / BI @ New York）:")
        for r in res:
            print(f"  {r['similarity']:.3f}  {r['title'][:70]}  city={r['meta'].get('city') or r['meta'].get('city_raw')}  exp={r['meta'].get('min_experience_years')}")


if __name__ == "__main__":
    main()
