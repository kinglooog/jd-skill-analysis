"""分析层公共工具：读抽取结果、技能二进制矩阵、加权统计。"""
import os

import numpy as np
import pandas as pd

from ..common import abspath, get_logger, load_config

log = get_logger(__name__)


def load_extracted(cfg: dict, path: str | None = None) -> pd.DataFrame:
    p = abspath(path or os.path.join(cfg["paths"]["processed"], "jobs_extracted.parquet"))
    df = pd.read_parquet(p)
    df["job_id"] = df["job_id"].astype(str)
    if "role_family_rule" not in df.columns:
        df["role_family_rule"] = df.get("role_family")
    df["role_family_rule"] = df["role_family_rule"].fillna("Other")
    df["sample_weight"] = pd.to_numeric(df.get("sample_weight"), errors="coerce").fillna(1.0)
    df["skills_list"] = df["skills"].fillna("").map(lambda s: [x.strip() for x in str(s).split(";") if x.strip()])
    # 薪资清洗：normalized_salary 是数据集按年薪折算的字段，但存在明显脏数据：
    #  1 条 47,179,392（时薪误乘），39 条把时薪（如 80）当成 "YEARLY" 存进 normalized_salary
    # 只保留 10,000–1,000,000 美元/年的记录参与薪资分析
    salary_raw = pd.to_numeric(df.get("normalized_salary"), errors="coerce")
    df["salary"] = salary_raw.where((salary_raw >= 10_000) & (salary_raw <= 1_000_000))
    df["salary_raw"] = salary_raw
    df["city_clean"] = df["city_raw"].fillna("").astype(str).str.strip()
    bad_city = df["city_clean"].str.lower().isin({"united states", "us", "usa", "u.s.", "remote", "anywhere", "n/a", "nationwide"})
    df.loc[bad_city, "city_clean"] = ""
    return df


def skill_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """返回 0/1 DataFrame（行=JD，列=技能），按技能加权频次降序排列。"""
    from sklearn.preprocessing import MultiLabelBinarizer

    mlb = MultiLabelBinarizer()
    arr = mlb.fit_transform(df["skills_list"])
    X = pd.DataFrame(arr, index=df.index, columns=list(mlb.classes_), dtype=np.int8)
    return X


def weighted_rate(X: pd.DataFrame, weights: np.ndarray) -> pd.Series:
    w = np.asarray(weights, dtype=float)
    total = w.sum()
    if total <= 0:
        return pd.Series(0.0, index=X.columns)
    return pd.Series((X.values * w[:, None]).sum(axis=0) / total, index=X.columns)


def save_table(df: pd.DataFrame, cfg: dict, name: str, subdir: str = "tables") -> str:
    out_dir = os.path.join(abspath(cfg["paths"]["outputs"]), subdir)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, name)
    df.to_csv(path, index=False, encoding="utf-8-sig")
    log.info("写出 %s（%d 行）", path, len(df))
    return path
