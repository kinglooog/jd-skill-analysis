"""真实 JD 抽取结果抽查：失败原因、候选 vs 选中的技能、年限/城市与数据集字段对照。"""
import json
import sys

import pandas as pd

path = sys.argv[1] if len(sys.argv) > 1 else "data/processed/smoke_real.jsonl"
jobs = pd.read_parquet("data/processed/jobs_sample.parquet").set_index("job_id")
recs = [json.loads(l) for l in open(path, encoding="utf-8")]

for r in recs:
    if not r["ok"]:
        j = jobs.loc[r["job_id"]]
        print(f"FAIL {r['job_id']} attempt={r['attempt']} error={r['error']}\n  title={j['title']}\n  raw={(r['raw'] or '')[:300]}")

ok = [r for r in recs if r["ok"]]
for r in ok[:8]:
    j = jobs.loc[r["job_id"]]
    d = r["data"]
    print(f"\n{r['job_id']} | {j['title'][:50]} | {j['location']} | exp_level={j['formatted_experience_level']} | rule={j['role_family_rule']}")
    print(f"  candidates({len(r['candidates'])}): {r['candidates']}")
    print(f"  selected: {d['skills']} | other: {d['other_skills']}")
    print(f"  role={d['role_family']} | years={d['min_experience_years']} | city={d['city']} | edu={d['education']} | remote={d['remote']} | salary={d['salary_min']}-{d['salary_max']} {d['salary_period']}")
    print(f"  evidence: {d['evidence'][:3]}")

n_cand = sum(len(r["candidates"]) for r in recs) / len(recs)
n_sel = sum(len(r["data"]["skills"]) for r in ok) / max(len(ok), 1)
print(f"\navg candidates={n_cand:.1f}  avg selected={n_sel:.1f}  no-candidate JDs={sum(1 for r in recs if not r['candidates'])}")
