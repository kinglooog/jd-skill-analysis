"""分层抽样（不等比例 + 权重）。

设计（2026-12-28 拍板）：数据集是全行业的，技术/数据岗只占 10%。为了让技术岗分析有足够样本、
又保留市场全貌，采用不等比例分层抽样，并给每条记录一个权重 w_h = N_h / n_h（层人口 / 层抽样数），
市场级统计量用权重还原，岗位族级统计量直接用层内样本。

配置（config.yaml → data.strata_fixed）：{"岗位族": 固定抽样数 或 -1 表示全取}，未列出的岗位族按人口比例分剩余名额。
"""
import os

import pandas as pd

from ..common import abspath, get_logger

log = get_logger(__name__)
BY = "role_family_rule"


def allocate_strata(pop: pd.Series, n: int, fixed: dict[str, int] | None = None) -> pd.Series:
    """返回每层抽样数。fixed 指定的层按固定数（-1 = 全取），其余按人口比例分剩余名额（每层至少 1）。"""
    fixed = {k: int(v) for k, v in (fixed or {}).items() if k in pop.index}
    alloc = pd.Series(0, index=pop.index, dtype=int)
    for k, v in fixed.items():
        alloc[k] = len(pop) and min(pop[k], pop[k] if v == -1 else v)
    remaining = n - int(alloc.sum())
    rest = [k for k in pop.index if k not in fixed]
    if remaining <= 0:
        return alloc
    counts = pop.loc[rest]
    alloc_rest = (counts / counts.sum() * remaining).round().astype(int).clip(lower=1)
    while alloc_rest.sum() > remaining:
        alloc_rest[alloc_rest.idxmax()] -= 1
    while alloc_rest.sum() < remaining:
        k = alloc_rest.idxmax()
        if alloc_rest[k] < counts[k]:
            alloc_rest[k] += 1
        else:
            alloc_rest[counts.idxmax()] += 1
    for k in rest:
        alloc[k] = min(int(alloc_rest[k]), int(pop[k]))
    return alloc


def stratified_sample(df: pd.DataFrame, n: int, seed: int, fixed: dict[str, int] | None = None) -> pd.DataFrame:
    """不等比例分层抽样；返回带 sample_weight 列的样本。"""
    pop = df[BY].value_counts()
    alloc = allocate_strata(pop, n, fixed)
    parts = []
    for k, g in df.groupby(BY):
        k_n = int(alloc.get(k, 0))
        if k_n <= 0:
            continue
        part = g if k_n >= len(g) else g.sample(n=k_n, random_state=seed)
        part = part.copy()
        part["sample_weight"] = len(g) / k_n
        parts.append(part)
    return pd.concat(parts).sort_index().reset_index(drop=True)


def proportional_sample(df: pd.DataFrame, n: int, seed: int, min_per_stratum: int = 5) -> pd.DataFrame:
    """等比例分层抽样（用于评测集：反映样本结构而不是人口结构）。"""
    counts = df[BY].value_counts()
    alloc = (counts / counts.sum() * n).round().astype(int).clip(lower=min_per_stratum)
    while alloc.sum() > n:
        alloc[alloc.idxmax()] -= 1
    parts = [g.sample(n=min(int(alloc[k]), len(g)), random_state=seed) for k, g in df.groupby(BY)]
    return pd.concat(parts).sort_index().reset_index(drop=True)


def make_samples(cfg: dict, clean_df: pd.DataFrame) -> dict[str, str]:
    data_cfg = cfg["data"]
    n, eval_n, seed = int(data_cfg["sample_size"]), int(data_cfg["eval_size"]), int(data_cfg["seed"])
    fixed = (data_cfg.get("strata_fixed") or {})
    proc = abspath(cfg["paths"]["processed"])
    os.makedirs(proc, exist_ok=True)

    sample = stratified_sample(clean_df, n, seed, fixed)
    eval_set = proportional_sample(sample, eval_n, seed + 1)

    paths = {
        "clean": os.path.join(proc, "jobs_clean.parquet"),
        "sample": os.path.join(proc, "jobs_sample.parquet"),
        "eval": abspath(os.path.join(cfg["paths"]["eval"], "jobs_eval.parquet")),
    }
    clean_df.to_parquet(paths["clean"], index=False)
    sample.to_parquet(paths["sample"], index=False)
    os.makedirs(os.path.dirname(paths["eval"]), exist_ok=True)
    eval_set.to_parquet(paths["eval"], index=False)

    pop = clean_df[BY].value_counts()
    smp = sample[BY].value_counts().reindex(pop.index).fillna(0).astype(int)
    weights = [round(p / s, 3) if s else float("nan") for p, s in zip(pop.values, smp.values)]
    summary = pd.DataFrame({
        "role_family": pop.index, "population_rows": pop.values, "sample_rows": smp.values,
        "sample_weight": weights,
        "population_share": (pop.values / pop.sum()).round(4),
        "sample_share": (smp.values / smp.values.sum()).round(4),
    })
    summary_path = os.path.join(cfg["paths"]["outputs"], "sampling_summary.csv")
    os.makedirs(os.path.dirname(abspath(summary_path)), exist_ok=True)
    summary.to_csv(abspath(summary_path), index=False, encoding="utf-8-sig")
    log.info("清洗 %d 条 → 抽样 %d 条（不等比例分层+权重），评测集 %d 条", len(clean_df), len(sample), len(eval_set))
    print(summary.to_string(index=False))
    return paths
