"""合并子代理标注结果 → outputs/annotation_ai_draft.csv（AI 辅助初标），并做校验与差异统计。

用法：
    python scripts/dev/merge_annotation_draft.py
"""
import json
import os
import sys

import pandas as pd

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.extract.skills_dict import SKILLS  # noqa: E402
from src.ingest.role_map import ROLES  # noqa: E402

EDU = {"high_school", "associate", "bachelor", "master", "phd"}
REMOTE = {"onsite", "hybrid", "remote"}


def main():
    tpl = pd.read_csv(os.path.join(ROOT, "outputs", "annotation_template.csv"), encoding="utf-8-sig", dtype=str).fillna("")
    out_dir = os.path.join(ROOT, "data", "dev", "annotation_out")
    files = sorted(f for f in os.listdir(out_dir) if f.startswith("batch_") and f.endswith(".json"))
    ann = {}
    problems = []
    for f in files:
        with open(os.path.join(out_dir, f), encoding="utf-8") as fh:
            rows = json.load(fh)
        for r in rows:
            jid = str(r.get("job_id"))
            if jid in ann:
                problems.append(f"duplicate job_id {jid}")
            ann[jid] = r
    tpl_ids = [str(x) for x in tpl["job_id"]]
    missing = [j for j in tpl_ids if j not in ann]
    extra = [j for j in ann if j not in set(tpl_ids)]
    print(f"batch files: {len(files)}; annotated: {len(ann)}; missing: {len(missing)}; extra: {len(extra)}")
    if missing:
        print("missing ids:", missing[:20])
    if extra:
        print("extra ids:", extra[:20])

    for jid, r in ann.items():
        for s in r.get("skills") or []:
            if s not in SKILLS:
                problems.append(f"{jid}: unknown skill '{s}'")
        if r.get("education") not in (None, "") and r["education"] not in EDU:
            problems.append(f"{jid}: bad education {r.get('education')}")
        if r.get("remote") not in (None, "") and r["remote"] not in REMOTE:
            problems.append(f"{jid}: bad remote {r.get('remote')}")
        if r.get("role_family") not in ROLES:
            problems.append(f"{jid}: bad role_family {r.get('role_family')}")

    if problems:
        print(f"problems ({len(problems)}):")
        for p in problems[:40]:
            print("  ", p)

    # 写出 AI 初标 CSV（保留模板顺序和原始列）
    out = tpl.copy()
    for col in ("done", "gold_skills", "gold_education", "gold_min_experience_years", "gold_city", "gold_role_family", "gold_remote", "notes"):
        out[col] = ""
    for i, jid in enumerate(tpl_ids):
        r = ann.get(jid)
        if not r:
            continue
        out.loc[i, "done"] = "Y"
        out.loc[i, "gold_skills"] = ";".join(r.get("skills") or [])
        out.loc[i, "gold_education"] = r.get("education") or ""
        out.loc[i, "gold_min_experience_years"] = "" if r.get("min_experience_years") is None else str(r["min_experience_years"])
        out.loc[i, "gold_city"] = r.get("city") or ""
        out.loc[i, "gold_role_family"] = r.get("role_family") or ""
        out.loc[i, "gold_remote"] = r.get("remote") or ""
        out.loc[i, "notes"] = r.get("notes") or ""
    out_path = os.path.join(ROOT, "outputs", "annotation_ai_draft.csv")
    out.to_csv(out_path, index=False, encoding="utf-8-sig")
    print("written:", out_path, "rows:", len(out))

    # 简单统计 + 与 0.8B 预测差异
    n_skills = [len(ann.get(j, {}).get("skills") or []) for j in tpl_ids]
    print(f"avg gold skills: {sum(n_skills) / max(len(n_skills), 1):.2f}; zero-skill rows: {sum(1 for x in n_skills if x == 0)}")
    for k in ("education", "remote", "role_family"):
        vals = pd.Series([ann.get(j, {}).get(k) for j in tpl_ids]).value_counts(dropna=False).to_dict()
        print(k, vals)

    pred_path = os.path.join(ROOT, "data", "processed", "jobs_extracted.parquet")
    if os.path.exists(pred_path) and not missing:
        pred = pd.read_parquet(pred_path).set_index("job_id")
        diff_skill = diff_fields = 0
        for jid in tpl_ids:
            r = ann[jid]
            if jid not in pred.index:
                continue
            pr = pred.loc[jid]
            ps = set(str(pr["skills"]).split(";")) - {""} if pd.notna(pr["skills"]) else set()
            if set(r.get("skills") or []) != ps:
                diff_skill += 1
            for k, pk in (("education", "education"), ("city", "city"), ("remote", "remote"), ("role_family", "role_family")):
                gv = r.get(k)
                pv = pr.get(pk) if pd.notna(pr.get(pk)) else None
                if (gv or None) != (pv or None):
                    diff_fields += 1
        print(f"vs 0.8B predictions: rows with skill diff {diff_skill}/{len(tpl_ids)}, field diffs {diff_fields}")


if __name__ == "__main__":
    main()
