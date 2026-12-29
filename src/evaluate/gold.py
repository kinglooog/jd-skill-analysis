"""gold 集管理：生成人工标注模板 → 导入标注结果 → gold.jsonl。

流程：
  1. python scripts/run_eval.py --make-template
       读取 data/eval/jobs_eval.parquet（200 条），写出 outputs/annotation_template.csv
       列：job_id, title, company_name, location, suggested_skills, description, 以及待填的 gold_* 列 和 done 标记
  2. 人工在 Excel 中填写 gold_skills（分号分隔规范技能名）、gold_education、gold_min_experience_years、
     gold_city、gold_role_family、gold_remote，并在 done 列填 Y
  3. python scripts/run_eval.py --import-annotated outputs/annotation_template.csv
       校验并写出 data/eval/gold.jsonl
"""
import json
import os

import pandas as pd

from ..common import abspath, get_logger
from ..extract.skills_dict import normalize_skill
from ..ingest.role_map import ROLES

log = get_logger(__name__)
EDU = {"high_school", "associate", "bachelor", "master", "phd"}
REMOTE = {"onsite", "hybrid", "remote"}


def make_template(cfg: dict, out_path: str | None = None) -> str:
    src = abspath(os.path.join(cfg["paths"]["eval"], "jobs_eval.parquet"))
    if not os.path.exists(src):
        raise FileNotFoundError(f"缺少评测抽样文件: {src}（先运行 --stage sample）")
    df = pd.read_parquet(src)
    from ..extract.skills_dict import keyword_hits

    out = pd.DataFrame({
        "job_id": df["job_id"].astype(str),
        "title": df["title"],
        "company_name": df.get("company_name"),
        "location": df.get("location"),
        "suggested_skills": df["description_clean"].map(lambda s: ";".join(sorted(keyword_hits(str(s))))),
        "description": df["description_clean"],
        "done": "",
        "gold_skills": "",
        "gold_education": "",
        "gold_min_experience_years": "",
        "gold_city": "",
        "gold_role_family": "",
        "gold_remote": "",
        "notes": "",
    })
    out_path = abspath(out_path or os.path.join(cfg["paths"]["outputs"], "annotation_template.csv"))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    out.to_csv(out_path, index=False, encoding="utf-8-sig")
    log.info("标注模板已写出: %s（%d 条）", out_path, len(out))
    return out_path


def _split_skills(text) -> tuple[list[str], list[str]]:
    if text is None or (isinstance(text, float) and pd.isna(text)):
        return [], []
    raw = str(text).replace("；", ";").replace(",", ";")
    out, unknown = [], []
    for s in raw.split(";"):
        s = s.strip()
        if not s:
            continue
        canon = normalize_skill(s)
        if canon:
            if canon not in out:
                out.append(canon)
        else:
            unknown.append(s)
    return out, unknown


def import_annotated(csv_path: str, cfg: dict, out_path: str | None = None) -> str:
    df = pd.read_csv(abspath(csv_path), encoding="utf-8-sig", dtype=str).fillna("")
    if "done" not in df.columns:
        raise ValueError("缺少 done 列（填 Y 表示已标注）")
    done = df[df["done"].str.strip().str.upper() == "Y"]
    if len(done) == 0:
        raise ValueError("没有已标注的行（done=Y）")
    records, warnings = [], []
    for _, r in done.iterrows():
        skills, unknown = _split_skills(r.get("gold_skills", ""))
        if unknown:
            warnings.append(f"{r['job_id']}: 词典外技能 {unknown}（已忽略，请改用规范名或留空）")
        edu = r.get("gold_education", "").strip().lower() or None
        if edu and edu not in EDU:
            warnings.append(f"{r['job_id']}: education={edu} 不在 {sorted(EDU)}")
            edu = None
        role = r.get("gold_role_family", "").strip() or None
        if role and role not in ROLES:
            warnings.append(f"{r['job_id']}: role_family={role} 不在 {list(ROLES)}")
            role = None
        remote = r.get("gold_remote", "").strip().lower() or None
        if remote and remote not in REMOTE:
            warnings.append(f"{r['job_id']}: remote={remote} 不在 {sorted(REMOTE)}")
            remote = None
        years = r.get("gold_min_experience_years", "").strip()
        try:
            years = int(float(years)) if years else None
        except ValueError:
            warnings.append(f"{r['job_id']}: min_experience_years={years} 不是整数")
            years = None
        records.append({
            "job_id": str(r["job_id"]),
            "title": r.get("title", ""),
            "skills": skills,
            "education": edu,
            "min_experience_years": years,
            "city": (r.get("gold_city", "").strip() or None),
            "role_family": role,
            "remote": remote,
            "notes": r.get("notes", ""),
        })
    out_path = abspath(out_path or os.path.join(cfg["paths"]["eval"], "gold.jsonl"))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as fh:
        for rec in records:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    log.info("gold 集写出 %s：%d 条", out_path, len(records))
    for w in warnings[:20]:
        log.warning(w)
    if len(warnings) > 20:
        log.warning("... 另有 %d 条警告", len(warnings) - 20)
    return out_path


def load_gold(cfg: dict, path: str | None = None) -> dict[str, dict]:
    p = abspath(path or os.path.join(cfg["paths"]["eval"], "gold.jsonl"))
    if not os.path.exists(p):
        raise FileNotFoundError(f"gold 集不存在: {p}（先用 --make-template 标注并 --import-annotated）")
    gold = {}
    with open(p, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                r = json.loads(line)
                gold[str(r["job_id"])] = r
    return gold
