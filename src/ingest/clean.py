"""清洗与审计：每一步记录输入/删除行数，输出 cleaning_audit.csv。"""
import html
import re

import pandas as pd

from ..common import get_logger
from .role_map import map_role, map_seniority

log = get_logger(__name__)

KEEP_COLS = [
    "job_id", "title", "company_name", "location", "formatted_work_type", "remote_allowed",
    "min_salary", "med_salary", "max_salary", "pay_period", "currency", "normalized_salary", "compensation_type",
    "formatted_experience_level", "skills_desc", "original_listed_time",
]
_WS = re.compile(r"\s+")


def _audit(step: str, before: int, after: int, audit: list[dict]) -> None:
    audit.append({"step": step, "input_rows": before, "removed_rows": before - after,
                  "removed_ratio": round((before - after) / before, 4) if before else 0.0})
    log.info("%-22s %7d -> %7d  (-%d)", step, before, after, before - after)


def clean_text(s: str, max_chars: int = 4000) -> str:
    s = html.unescape(s or "")
    s = _WS.sub(" ", s).strip()
    return s[:max_chars]


def clean_postings(df: pd.DataFrame, cfg: dict | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    cfg = cfg or {}
    min_chars = int((cfg.get("data") or {}).get("min_desc_chars", 200))
    max_chars = int((cfg.get("data") or {}).get("max_desc_chars", 4000))
    audit: list[dict] = []
    before = len(df)

    # 1. 主键与描述非空
    df = df.dropna(subset=["description", "title"]).drop_duplicates(subset=["job_id"])
    _audit("drop_null_desc", before, len(df), audit)

    # 2. 描述过短
    before = len(df)
    desc = df["description"].astype(str)
    df = df[desc.str.len() >= min_chars]
    _audit("drop_short_desc", before, len(df), audit)

    # 3. 乱码 / 非 ASCII 占比过高
    before = len(df)
    non_ascii = desc.loc[df.index].map(lambda s: sum(1 for c in s if ord(c) > 127) / max(len(s), 1))
    df = df[non_ascii <= 0.3]
    _audit("drop_bad_encoding", before, len(df), audit)

    # 4. 完全重复（公司 + 标题 + 描述）
    before = len(df)
    df = df.drop_duplicates(subset=["company_name", "title", "description"])
    _audit("drop_exact_dup", before, len(df), audit)

    # 5. 文本规范化（不删行）
    out = pd.DataFrame(index=df.index)
    for col in KEEP_COLS:
        out[col] = df[col] if col in df.columns else None
    out["description_clean"] = df["description"].map(lambda s: clean_text(s, max_chars))
    out["desc_len"] = out["description_clean"].str.len()
    out["title_clean"] = df["title"].map(lambda s: _WS.sub(" ", html.unescape(str(s))).strip())
    _audit("normalize_text", len(out), len(out), audit)

    # 6. 标题规范化 → 岗位族 / 级别（不删行）
    out["role_family_rule"] = out["title"].map(map_role)
    out["seniority_title"] = out["title"].map(map_seniority)
    _audit("normalize_title", len(out), len(out), audit)

    # 派生字段
    out["remote_allowed"] = pd.to_numeric(out["remote_allowed"], errors="coerce").astype("Int64")
    if "original_listed_time" in out:
        out["posting_date"] = pd.to_datetime(pd.to_numeric(out["original_listed_time"], errors="coerce"), unit="ms", errors="coerce")
    loc = out["location"].fillna("").astype(str)
    parts = loc.str.split(",")
    out["city_raw"] = parts.str[0].str.strip()
    out["state_or_country"] = parts.str[1].str.strip().fillna("") if len(parts) else ""
    out = out.reset_index(drop=True)
    return out, pd.DataFrame(audit)
