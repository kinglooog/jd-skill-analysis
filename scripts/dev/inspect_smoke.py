"""查看冒烟测试结果：成功/失败原因、原始输出样例、与 ground truth 的对比。"""
import json
import sys
from collections import Counter

from src.extract.postprocess import finalize_record
from src.extract.synthetic import make_jds

path = sys.argv[1] if len(sys.argv) > 1 else "data/processed/smoke_results.jsonl"
recs = [json.loads(l) for l in open(path, encoding="utf-8")]
jobs = {j["job_id"]: j for j in make_jds(len(recs))}
print("ok:", Counter(r["ok"] for r in recs))
print("errors:", Counter((r.get("error") or "")[:80] for r in recs if not r["ok"]))
print("attempts:", Counter(r["attempt"] for r in recs))

# 与 ground truth 对比的聚合指标（只在合成数据上可用）
tp = pred_n = true_n = 0
years_ok = city_ok = role_ok = fields = 0
cand_recall_hit = cand_total = 0
for r in recs:
    if not r["ok"]:
        continue
    j = jobs[r["job_id"]]
    f = finalize_record(r, j)
    pred, true = set(f["skills"]), set(j["true_skills"])
    tp += len(pred & true)
    pred_n += len(pred)
    true_n += len(true)
    fields += 1
    years_ok += f["min_experience_years"] == j["true_years"]
    city_ok += (f["city"] or "").lower() == j["true_city"].lower()
    role_ok += f["role_family"] == j["true_role"]
    cand_recall_hit += len(true & set(r.get("candidates") or []))
    cand_total += len(true)
if pred_n and true_n:
    p, rc = tp / pred_n, tp / true_n
    print(f"\n== 合成数据指标（n={fields}）==")
    print(f"skills  P={p:.3f} R={rc:.3f} F1={2 * p * rc / max(p + rc, 1e-9):.3f}   候选阶段召回={cand_recall_hit / max(cand_total, 1):.3f}")
    print(f"years acc={years_ok / max(fields, 1):.2f}  city acc={city_ok / max(fields, 1):.2f}  role acc={role_ok / max(fields, 1):.2f}")
    print(f"avg prompt={sum(r['prompt_tokens'] for r in recs) / len(recs):.0f}  completion={sum(r['completion_tokens'] for r in recs) / len(recs):.0f}  "
          f"latency={sum(r['latency_ms'] for r in recs) / len(recs) / 1000:.2f}s")
for r in recs[:6]:
    j = jobs[r["job_id"]]
    f = finalize_record(r, j)
    print(f"\n--- {r['job_id']} ok={r['ok']} attempt={r['attempt']} prompt={r['prompt_tokens']} completion={r['completion_tokens']}")
    print("true skills:", j["true_skills"], "| years", j["true_years"], "| city", j["true_city"], "|", j["true_role"])
    if r["ok"]:
        print("pred skills:", f["skills"], "| other:", f["other_skills"], "| years", f["min_experience_years"], "| city", f["city"], "|", f["role_family"])
        print("unsupported:", f["unsupported_skills"])
    else:
        print("error:", r["error"])
        print("raw:", (r["raw"] or "")[:700])
