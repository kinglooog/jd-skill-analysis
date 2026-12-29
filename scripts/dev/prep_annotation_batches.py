"""为 200 条标注模板生成"压缩证据摘要"批次文件（给 AI 初标/人工核对用）。

每条 JD 提取：
  - title / location / desc_len / desc_head
  - skill_candidates（关键词候选，按词典）
  - skill_context：每个候选技能在原文中的上下文窗口（±75 字符）
  - edu_snippets / year_snippets / remote_snippets：相关句子
  - role_rule：规则映射的岗位族建议
输出 data/dev/annotation_batches/batch_01..08.json（每批 25 条）
"""
import json
import os
import re
import sys

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.extract.skills_dict import ALIASES, SKILLS, candidate_skills  # noqa: E402
from src.ingest.role_map import map_role  # noqa: E402

OUT_DIR = os.path.join(ROOT, "data", "dev", "annotation_batches")
BATCH = 25

EDU_RE = re.compile(r"(bachelor|master|ph\.?\s?d|doctorate|associate'?s? degree|associate degree|high school diploma|\bged\b|\bdegree\b|\bb\.?s\.?\b|\bm\.?s\.?\b|\bmba\b|equivalent experience)", re.I)
YEAR_RE = re.compile(r"(\d{1,2})\s*\+?\s*(?:-\s*\d{1,2}\s*)?(?:years?|yrs?)\b", re.I)
REMOTE_RE = re.compile(r"\b(remote|hybrid|on-?site|in[- ]office|work from home|in[- ]person)\b", re.I)


def _win(text: str, start: int, end: int, pad: int = 75) -> str:
    a, b = max(0, start - pad), min(len(text), end + pad)
    s = text[a:b].replace("\n", " ")
    return ("..." if a > 0 else "") + s + ("..." if b < len(text) else "")


def _snippets(text: str, pattern: re.Pattern, cap: int = 4, pad: int = 95) -> list[str]:
    out, seen = [], set()
    for m in pattern.finditer(text):
        key = m.start() // 60
        if key in seen:
            continue
        seen.add(key)
        out.append(_win(text, m.start(), m.end(), pad))
        if len(out) >= cap:
            break
    return out


def _skill_context(text: str, skill: str) -> str | None:
    s = SKILLS.get(skill)
    aliases = [skill] + (list(s.aliases) if s else [])
    low = text.lower()
    for a in aliases:
        pat = re.compile(r"(?<![a-zA-Z0-9])" + re.escape(a) + r"(?![a-zA-Z0-9])")
        # 技术词大小写敏感（与 skills_dict 保持一致）
        from src.extract.skills_dict import _alias_form
        form, cs = _alias_form(a.lower())
        m = re.search(r"(?<![a-zA-Z0-9])" + re.escape(form) + r"(?![a-zA-Z0-9])", text if cs else low)
        if m:
            return _win(text, m.start(), m.end(), 75)
    return None


def make_digest(row) -> dict:
    desc = str(row["description"] or "")
    cands = candidate_skills(desc, cap=30)
    return {
        "job_id": str(row["job_id"]),
        "title": str(row["title"]),
        "location": str(row["location"]),
        "desc_len": len(desc),
        "role_rule": map_role(str(row["title"])),
        "skill_candidates": cands,
        "skill_context": [{"skill": c, "ctx": _skill_context(desc, c)} for c in cands],
        "edu_snippets": _snippets(desc, EDU_RE, 4),
        "year_snippets": _snippets(desc, YEAR_RE, 4),
        "remote_snippets": _snippets(desc, REMOTE_RE, 3),
        "desc_head": desc[:260],
    }


def main():
    tpl = pd.read_csv(os.path.join(ROOT, "outputs", "annotation_template.csv"), encoding="utf-8-sig", dtype=str).fillna("")
    os.makedirs(OUT_DIR, exist_ok=True)
    for f in os.listdir(OUT_DIR):
        if f.startswith("batch_") and f.endswith(".json"):
            os.remove(os.path.join(OUT_DIR, f))
    n = len(tpl)
    for b, start in enumerate(range(0, n, BATCH), 1):
        rows = [make_digest(r) for _, r in tpl.iloc[start:start + BATCH].iterrows()]
        path = os.path.join(OUT_DIR, f"batch_{b:02d}.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False, indent=1)
        size = os.path.getsize(path)
        print(f"batch {b:02d}: {len(rows)} rows, {size / 1024:.1f} KB (~{size / 3.0:.0f} tokens)")
    print("total batches:", (n + BATCH - 1) // BATCH)


if __name__ == "__main__":
    main()
