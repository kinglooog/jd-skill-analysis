"""Flask 后端：为定制前端（webapp/templates/index.html）提供 JSON API。

启动：
    .venv\\Scripts\\python.exe webapp/server.py        # http://localhost:8000

API:
    GET  /api/meta                      选项 + 数据集摘要
    POST /api/query                     {role_family, city, education, years, user_skills} → 统计/差距/相似 JD
    POST /api/advice                    同上 → 追加 RAG 建议（本地 0.8B）
    GET  /api/dashboard?page=...        看板数据（overview/skills/cooccur/salary/city/quality）
"""
import math
import os
import sys

import numpy as np
import pandas as pd
from flask import Flask, jsonify, render_template, request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app.personalize import run_query  # noqa: E402
from src.analyze.common import load_extracted, skill_matrix  # noqa: E402
from src.analyze.cooccur import cooccurrence_tables  # noqa: E402
from src.analyze.salary import salary_tables  # noqa: E402
from src.common import abspath, load_config  # noqa: E402
from src.embed.encoder import get_model  # noqa: E402
from src.embed.store import get_collection  # noqa: E402
from src.extract.skills_dict import SKILLS, SKILL_NAMES  # noqa: E402
from src.rag.generate import generate_advice  # noqa: E402

app = Flask(__name__, template_folder=os.path.join(os.path.dirname(__file__), "templates"),
            static_folder=os.path.join(os.path.dirname(__file__), "static"))
app.config["JSON_AS_ASCII"] = False

CFG = load_config()
OUT_DIR = abspath(CFG["paths"]["outputs"])
print("[server] loading extracted data ...", flush=True)
DF = load_extracted(CFG)
print(f"[server] {len(DF)} jobs loaded; warming embedding/chroma ...", flush=True)
try:
    get_model(CFG)
    get_collection(CFG)
except Exception as exc:  # noqa: BLE001
    print("[server] warmup warning:", exc, flush=True)


def clean(o):
    """递归把 numpy / pandas / NaN 转成 JSON 安全值。"""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating, float)):
        v = float(o)
        return None if (math.isnan(v) or math.isinf(v)) else v
    if o is pd.NA or o is pd.NaT:
        return None
    if isinstance(o, pd.Timestamp):
        return o.strftime("%Y-%m-%d")
    return o


def j(response):
    return jsonify(clean(response))


def apply_filters(d: pd.DataFrame, roles: list, cities: list, remote: str, exp: str) -> pd.DataFrame:
    if roles:
        d = d[d["role_family_rule"].isin(roles)]
    if cities:
        d = d[d["city_clean"].isin(cities)]
    if remote and remote != "全部":
        d = d[d["remote"].fillna("未提及").astype(str) == remote]
    if exp and exp != "全部":
        e = pd.to_numeric(d["min_experience_years"], errors="coerce")
        if exp == "不限/未写":
            d = d[e.isna()]
        elif exp == "0-1年":
            d = d[e <= 1]
        elif exp == "2-3年":
            d = d[(e >= 2) & (e <= 3)]
        elif exp == "4-5年":
            d = d[(e >= 4) & (e <= 5)]
        elif exp == "6-9年":
            d = d[(e >= 6) & (e <= 9)]
        elif exp == "10年+":
            d = d[e >= 10]
    return d


def _split_arg(name):
    v = request.args.get(name, "").strip()
    return [x for x in v.split("|") if x] if v else []


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/meta")
def api_meta():
    roles = sorted(DF["role_family_rule"].dropna().unique().tolist())
    cities = DF["city_clean"].replace("", pd.NA).dropna().value_counts().head(30).index.tolist()
    salary_raw_n = int(DF["salary_raw"].notna().sum()) if "salary_raw" in DF else 0
    summary = {
        "n_jobs": int(len(DF)),
        "ok_rate": float(DF["ok"].mean()) if "ok" in DF else 1.0,
        "avg_skills": float(DF["n_skills"].mean()) if "n_skills" in DF else 0.0,
        "salary_coverage": float(DF["salary"].notna().mean()),
        "remote_coverage": float(DF["remote"].notna().mean()) if "remote" in DF else 0.0,
        "salary_dropped": int(salary_raw_n - DF["salary"].notna().sum()),
    }
    return j({"roles": roles, "cities": cities, "skills": sorted(SKILL_NAMES), "summary": summary,
              "skill_categories": {name: s.category for name, s in SKILLS.items()}})


@app.route("/api/query", methods=["POST"])
def api_query():
    body = request.get_json(force=True, silent=True) or {}
    role = body.get("role_family")
    if not role:
        return j({"error": "请选择目标岗位族"}), 400
    profile = {
        "role_family": role,
        "city": body.get("city") or None,
        "education": body.get("education") or None,
        "years": (int(body["years"]) if body.get("years") is not None and body.get("years") != "" else None),
        "user_skills": list(body.get("user_skills") or []),
    }
    res = run_query(DF, CFG, **profile, with_advice=False, retrieve=True)
    return j(res)


@app.route("/api/advice", methods=["POST"])
def api_advice():
    body = request.get_json(force=True, silent=True) or {}
    role = body.get("role_family")
    if not role:
        return j({"error": "请选择目标岗位族"}), 400
    profile = {
        "role_family": role,
        "city": body.get("city") or None,
        "education": body.get("education") or None,
        "years": (int(body["years"]) if body.get("years") is not None and body.get("years") != "" else None),
        "user_skills": list(body.get("user_skills") or []),
    }
    res = run_query(DF, CFG, **profile, with_advice=False, retrieve=True)
    adv = generate_advice(profile, res["stats"], res["similar_jds"], CFG)
    adv = dict(adv)
    adv.pop("info", None)
    adv["n_similar"] = len(res["similar_jds"])
    adv["cited_items"] = [
        {"id": f"J{i}", "title": s["title"], "company": s["company"]}
        for i, s in enumerate(res["similar_jds"][:5], 1) if f"J{i}" in (adv.get("cited") or [])
    ]
    return j(adv)


def _read_csv(name):
    p = os.path.join(OUT_DIR, name)
    if not os.path.exists(p):
        return None
    return pd.read_csv(p, encoding="utf-8-sig").to_dict("records")


_QUALITY_CACHE = None


def _quality_payload():
    """结构化评测数据（首次请求时计算并缓存）。"""
    global _QUALITY_CACHE
    if _QUALITY_CACHE is not None:
        return _QUALITY_CACHE
    from src.evaluate.baseline import baseline_predictions
    from src.evaluate.gold import load_gold
    from src.evaluate.metrics import evaluate, load_predictions

    gold = load_gold(CFG)
    preds = load_predictions(abspath(os.path.join(CFG["paths"]["processed"], "jobs_extracted.parquet")))
    res_llm = evaluate(gold, preds)
    m_llm = res_llm.summary()
    m_base = None
    jobs_p = abspath(os.path.join(CFG["paths"]["eval"], "jobs_eval.parquet"))
    if os.path.exists(jobs_p):
        jobs = pd.read_parquet(jobs_p)
        jobs["job_id"] = jobs["job_id"].astype(str)
        jobs = jobs[jobs["job_id"].isin(gold.keys())]
        if len(jobs):
            m_base = evaluate(gold, baseline_predictions(jobs)).summary()
    ablation = []
    abl_p = os.path.join(OUT_DIR, "ablation_results.json")
    if os.path.exists(abl_p):
        import json as _json
        ablation = _json.load(open(abl_p, encoding="utf-8"))
    report_path = os.path.join(OUT_DIR, "evaluation_report.md")
    report_md = open(report_path, encoding="utf-8").read() if os.path.exists(report_path) else ""
    lat = DF["latency_ms"].astype(float) / 1000 if "latency_ms" in DF else pd.Series(dtype=float)
    hist = []
    if len(lat):
        clipped = lat.clip(upper=lat.quantile(0.99))
        counts, edges = np.histogram(clipped, bins=40)
        hist = [{"x": round(float((edges[i] + edges[i + 1]) / 2), 2), "count": int(counts[i])} for i in range(len(counts))]
    payload = {
        "summary": {
            "n_jobs": int(len(DF)), "ok_rate": float(DF["ok"].mean()),
            "avg_latency": round(float(lat.mean()), 2) if len(lat) else None,
            "median_latency": round(float(lat.median()), 2) if len(lat) else None,
            "avg_prompt": round(float(DF["prompt_tokens"].mean()), 0) if "prompt_tokens" in DF else None,
            "avg_completion": round(float(DF["completion_tokens"].mean()), 0) if "completion_tokens" in DF else None,
        },
        "llm": m_llm, "baseline": m_base, "ablation": ablation,
        "missed_top": res_llm.missed.most_common(15), "extra_top": res_llm.extra.most_common(15),
        "report_md": report_md, "latency_hist": hist,
    }
    _QUALITY_CACHE = payload
    return payload


@app.route("/api/dashboard")
def api_dashboard():
    page = request.args.get("page", "overview")
    roles = _split_arg("roles")
    cities = _split_arg("cities")
    remote = request.args.get("remote", "全部")
    exp = request.args.get("exp", "全部")

    if page == "overview":
        vc = DF["role_family_rule"].value_counts()
        audits = {
            "cleaning": _read_csv("cleaning_audit.csv"),
            "sampling": _read_csv("sampling_summary.csv"),
            "dedupe": _read_csv("dedupe_audit.csv"),
        }
        # 数据处理管道各阶段规模
        raw_n = int(audits["cleaning"][0]["input_rows"]) if audits["cleaning"] else len(DF)
        clean_n = int(sum(r["sample_rows"] for r in audits["sampling"])) if audits["sampling"] else len(DF)
        clean_total = int(audits["cleaning"][-1]["input_rows"] - audits["cleaning"][-1]["removed_rows"]) if audits["cleaning"] else len(DF)
        sample_n = int(sum(r["sample_rows"] for r in audits["sampling"])) if audits["sampling"] else len(DF)
        dedupe_n = int(audits["dedupe"][0]["clusters"]) if audits["dedupe"] else len(DF)
        pipeline = [
            {"stage": "原始 JD", "n": raw_n, "note": "Kaggle LinkedIn Job Postings"},
            {"stage": "清洗过滤", "n": clean_total, "note": "去空值 / 短文本 / 完全重复"},
            {"stage": "分层抽样", "n": sample_n, "note": "1 万条，按岗位族不等比例 + 权重"},
            {"stage": "向量去重", "n": dedupe_n, "note": "bge-small + 0.95 阈值 + 标题闸门"},
            {"stage": "结构化抽取", "n": int(len(DF)), "note": "本地 0.8B，100% 成功"},
        ]
        return j({
            "summary": {
                "n_jobs": int(len(DF)),
                "ok_rate": float(DF["ok"].mean()),
                "avg_skills": float(DF["n_skills"].mean()),
                "salary_coverage": float(DF["salary"].notna().mean()),
                "remote_coverage": float(DF["remote"].notna().mean()),
            },
            "role_counts": [{"role": r, "count": int(n), "share": round(float(n / max(len(DF), 1)) * 100, 1)} for r, n in vc.items()],
            "pipeline": pipeline,
            "audits": audits,
        })

    d = apply_filters(DF, roles, cities, remote, exp)
    base = {"n": int(len(d)), "n_all": int(len(DF))}

    if page == "skills":
        if len(d) == 0:
            return j({**base, "top": [], "heatmap": {"skills": [], "roles": [], "values": []}})
        X = skill_matrix(d)
        share = X.mean(axis=0).sort_values(ascending=False)
        top = [{"skill": s, "share": round(float(v) * 100, 1), "jd_count": int(X[s].sum()),
                "category": SKILLS[s].category if s in SKILLS else "其他"} for s, v in share.head(20).items()]
        skills15 = share.head(15).index.tolist()
        roles_list = [r for r, g in sorted(d.groupby("role_family_rule"), key=lambda kv: -len(kv[1])) if len(g) >= 30]
        values = []
        for role in roles_list:
            g = d[d["role_family_rule"] == role]
            values.append([round(float(v) * 100, 1) for v in X.loc[g.index, skills15].mean(axis=0).values])
        summary = {
            "n": int(len(d)), "avg_skills": round(float(d["n_skills"].mean()) if "n_skills" in d else 0, 2),
            "top_skill": top[0] if top else None, "n_skills_covered": int((share > 0).sum()),
            "top10_concentration": round(float(share.head(10).sum()) / max(float(share.sum()), 1e-9), 3),
        }
        return j({**base, "top": top, "summary": summary, "heatmap": {"skills": skills15, "roles": roles_list, "values": values}})

    if page == "cooccur":
        if len(d) < 30:
            return j({**base, "error": "样本不足 30 条，无法稳定统计技能组合"})
        t = cooccurrence_tables(d, min_support=0.01, top_pairs=60, top_triples=30)
        pairs = t["skill_pairs"]
        triples = t["skill_triples"]
        pairs_out = []
        if pairs is not None and len(pairs):
            for _, r in pairs.sort_values("lift", ascending=False).head(30).iterrows():
                pairs_out.append({"a": r["skill_a"], "b": r["skill_b"], "support": round(float(r["support"]) * 100, 2),
                                  "lift": round(float(r["lift"]), 2), "count": int(r["jd_count"])})
        triples_out = []
        if triples is not None and len(triples):
            for _, r in triples.head(15).iterrows():
                triples_out.append({"a": r["skill_a"], "b": r["skill_b"], "c": r["skill_c"],
                                    "support": round(float(r["support"]) * 100, 2), "lift": round(float(r["lift"]), 2),
                                    "count": int(r["jd_count"])})
        return j({**base, "pairs": pairs_out, "triples": triples_out,
                  "summary": {"n_pairs": len(pairs_out), "n_triples": len(triples_out),
                              "top_pair": pairs_out[0] if pairs_out else None}})

    if page == "salary":
        ds = d[d["salary"].notna()]
        raw_n = int(d["salary_raw"].notna().sum()) if "salary_raw" in d else 0
        if len(ds) == 0:
            return j({**base, "n_sal": 0, "coverage": 0.0, "dropped": raw_n})
        order = ds.groupby("role_family_rule")["salary"].median().sort_values(ascending=False).index.tolist()
        box = []
        role_stats = []
        for role in order:
            vals = ds.loc[ds["role_family_rule"] == role, "salary"].dropna().astype(float).tolist()
            if len(vals) >= 5:
                box.append({"role": role, "values": [round(v, 0) for v in vals], "n": len(vals)})
                arr = np.array(vals)
                role_stats.append({"role": role, "n": len(vals), "median": round(float(np.median(arr))),
                                   "p25": round(float(np.percentile(arr, 25))), "p75": round(float(np.percentile(arr, 75))),
                                   "mean": round(float(arr.mean()))})
        g = ds[ds["city_clean"] != ""].groupby("city_clean")["salary"].agg(["count", "median"]).reset_index()
        g = g[g["count"] >= 20].sort_values("median", ascending=False).head(12)
        city_med = [{"city": r["city_clean"], "median": round(float(r["median"])), "count": int(r["count"])} for _, r in g.iterrows()]
        e = pd.to_numeric(ds["min_experience_years"], errors="coerce")
        exp_rows = []
        for label, mask in (("0-1年", e <= 1), ("2-3年", (e >= 2) & (e <= 3)), ("4-5年", (e >= 4) & (e <= 5)),
                            ("6-9年", (e >= 6) & (e <= 9)), ("10年+", e >= 10)):
            s = ds.loc[mask, "salary"]
            if len(s) >= 5:
                exp_rows.append({"label": label, "n": int(len(s)), "median": round(float(s.median()))})
        prem = salary_tables(d, min_group=30)["skill_premium"]
        prem_out = []
        if prem is not None and len(prem):
            for _, r in prem.head(30).iterrows():
                prem_out.append({"role": r["role_family"], "skill": r["skill"], "n_yes": int(r["n_yes"]), "n_no": int(r["n_no"]),
                                 "median_yes": round(float(r["median_yes"])), "median_no": round(float(r["median_no"])),
                                 "premium": round(float(r["premium"])), "premium_pct": float(r["premium_pct"] or 0)})
        hist = []
        counts, edges = np.histogram(ds["salary"].clip(upper=300000), bins=30)
        hist = [{"x": round(float((edges[i] + edges[i + 1]) / 2), 0), "count": int(counts[i])} for i in range(len(counts))]
        sal_summary = {
            "median": round(float(ds["salary"].median())), "p25": round(float(ds["salary"].quantile(0.25))),
            "p75": round(float(ds["salary"].quantile(0.75))), "mean": round(float(ds["salary"].mean())),
            "salary_n": int(len(ds)), "coverage": round(len(ds) / max(len(d), 1), 4),
        }
        return j({**base, "n_sal": int(len(ds)), "coverage": round(len(ds) / max(len(d), 1), 4),
                  "dropped": int(raw_n - len(ds)), "box": box, "role_stats": role_stats, "hist": hist,
                  "summary": sal_summary, "city_med": city_med, "exp": exp_rows, "premium": prem_out})

    if page == "city":
        dc = d[d["city_clean"] != ""]
        if len(dc) == 0:
            return j({**base, "cities": [], "top_skills": {}})
        rows = []
        for city, g in dc.groupby("city_clean"):
            s = g["salary"].dropna()
            rows.append({"city": city, "job_n": int(len(g)), "salary_n": int(len(s)),
                         "median": round(float(s.median())) if len(s) >= 5 else None})
        rows.sort(key=lambda x: -x["job_n"])
        top20 = rows[:20]
        X = skill_matrix(dc)
        top_skills = {}
        for item in top20[:15]:
            city = item["city"]
            g = dc[dc["city_clean"] == city]
            sh = X.loc[g.index].mean(axis=0).sort_values(ascending=False).head(10)
            top_skills[city] = [{"skill": s, "share": round(float(v) * 100, 1)} for s, v in sh.items() if v > 0]
        return j({**base, "cities": top20, "top_skills": top_skills})

    if page == "quality":
        return j(_quality_payload())

    return j({"error": "unknown page"}), 404


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=8000, debug=False, threaded=True)
