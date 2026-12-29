"""关键词 + 正则基线（不用 LLM）。"""
import re

import pandas as pd

from ..extract.skills_dict import keyword_hits
from ..ingest.role_map import map_role

_EDU_PATTERNS = [
    ("phd", r"\b(ph\.?\s?d|doctorate|doctoral)\b"),
    ("master", r"\b(master'?s?|m\.?s\.?|m\.?a\.?|mba)\b"),
    ("bachelor", r"\b(bachelor'?s?|b\.?s\.?|b\.?a\.?|bsc|ba)\b"),
    ("associate", r"\b(associate'?s? degree|associate degree)\b"),
    ("high_school", r"\b(high school diploma|ged)\b"),
]
_YEARS_RE = re.compile(r"(\d{1,2})\s*\+?\s*(?:-\s*\d{1,2}\s*)?(?:years?|yrs?)\b", re.IGNORECASE)
_YEARS_REQ_RE = re.compile(r"(?:at least|minimum(?: of)?|min\.?)\s*(\d{1,2})\s*\+?\s*(?:years?|yrs?)", re.IGNORECASE)
_REMOTE_PATTERNS = [
    ("remote", r"\b(fully remote|remote[- ]first|work from home|100% remote|remote position|remote role|remote work)\b"),
    ("hybrid", r"\bhybrid\b"),
    ("onsite", r"\b(on-?site|in[- ]office|in person)\b"),
]


def baseline_education(text: str):
    t = (text or "").lower()
    for label, pat in _EDU_PATTERNS:
        if re.search(pat, t):
            return label
    return None


def baseline_years(text: str):
    t = text or ""
    m = _YEARS_REQ_RE.search(t)
    if m:
        return int(m.group(1))
    vals = [int(m.group(1)) for m in _YEARS_RE.finditer(t) if 0 < int(m.group(1)) <= 20]
    return min(vals) if vals else None


def baseline_remote(text: str):
    t = (text or "").lower()
    for label, pat in _REMOTE_PATTERNS:
        if re.search(pat, t):
            return label
    return None


def baseline_city(location):
    if location is None or (isinstance(location, float) and pd.isna(location)):
        return None
    first = str(location).split(",")[0].strip()
    return first or None


def baseline_predictions(jobs: pd.DataFrame) -> dict[str, dict]:
    """对 jobs（含 job_id,title,location,description_clean）生成与 LLM 相同格式的预测。"""
    out = {}
    for _, r in jobs.iterrows():
        desc = str(r.get("description_clean") or "")
        out[str(r["job_id"])] = {
            "ok": True,
            "skills": sorted(keyword_hits(desc)),
            "education": baseline_education(desc),
            "min_experience_years": baseline_years(desc),
            "city": baseline_city(r.get("location")),
            "role_family": map_role(str(r.get("title") or "")),
            "remote": baseline_remote(desc),
            "unsupported_skills": [],
            "skills_without_quote": [],
        }
    return out
