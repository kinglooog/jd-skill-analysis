"""评测指标：技能集合级微平均 P/R/F1、字段准确率、幻觉率、错误分析。"""
import re
from collections import Counter
from dataclasses import dataclass, field

import pandas as pd

from ..common import get_logger

log = get_logger(__name__)


def _split(value) -> list[str]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    return [s.strip() for s in str(value).split(";") if s.strip()]


def load_predictions(path: str) -> dict[str, dict]:
    """读取抽取结果（parquet 宽表 或 jsonl 原始缓存），返回 {job_id: 规范化记录}。"""
    if path.endswith(".parquet"):
        df = pd.read_parquet(path)
        out = {}
        for _, r in df.iterrows():
            out[str(r["job_id"])] = {
                "ok": bool(r.get("ok", True)),
                "skills": _split(r.get("skills")),
                "education": (r.get("education") if pd.notna(r.get("education")) else None),
                "min_experience_years": (int(r["min_experience_years"]) if pd.notna(r.get("min_experience_years")) else None),
                "city": (r.get("city") if pd.notna(r.get("city")) else None),
                "role_family": (r.get("role_family") if pd.notna(r.get("role_family")) else None),
                "remote": (r.get("remote") if pd.notna(r.get("remote")) else None),
                "unsupported_skills": _split(r.get("unsupported_skills")),
                "skills_without_quote": _split(r.get("skills_without_quote")),
            }
        return out
    import json

    out = {}
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            d = r.get("data") or {}
            out[str(r["job_id"])] = {
                "ok": bool(r.get("ok")),
                "skills": list(d.get("skills") or []),
                "education": d.get("education"),
                "min_experience_years": d.get("min_experience_years"),
                "city": d.get("city"),
                "role_family": d.get("role_family"),
                "remote": d.get("remote"),
                "unsupported_skills": [],
                "skills_without_quote": [],
            }
    return out


def _norm_city(c):
    if not c:
        return None
    return re.sub(r"\s+", " ", str(c).split(",")[0].strip().lower())


def _norm_edu(e):
    return str(e).strip().lower() if e else None


@dataclass
class EvalResult:
    n: int = 0
    skill_tp: int = 0
    skill_pred: int = 0
    skill_gold: int = 0
    field_correct: dict = field(default_factory=lambda: {"education": [0, 0], "role_family": [0, 0], "city": [0, 0], "remote": [0, 0], "min_experience_years": [0, 0]})
    hallucinated: int = 0
    quote_missing: int = 0
    details: list = field(default_factory=list)
    missed: Counter = field(default_factory=Counter)
    extra: Counter = field(default_factory=Counter)

    @property
    def skill_p(self):
        return self.skill_tp / self.skill_pred if self.skill_pred else 0.0

    @property
    def skill_r(self):
        return self.skill_tp / self.skill_gold if self.skill_gold else 0.0

    @property
    def skill_f1(self):
        p, r = self.skill_p, self.skill_r
        return 2 * p * r / (p + r) if p + r else 0.0

    def summary(self) -> dict:
        d = {
            "n": self.n, "skill_P": round(self.skill_p, 3), "skill_R": round(self.skill_r, 3), "skill_F1": round(self.skill_f1, 3),
            "skill_tp": self.skill_tp, "skill_pred": self.skill_pred, "skill_gold": self.skill_gold,
            "hallucination_rate": round(self.hallucinated / self.skill_pred, 4) if self.skill_pred else 0.0,
            "quote_miss_rate": round(self.quote_missing / self.skill_pred, 4) if self.skill_pred else 0.0,
        }
        for k, (c, t) in self.field_correct.items():
            d[f"{k}_acc"] = round(c / t, 3) if t else None
            d[f"{k}_n"] = t
        return d


def evaluate(gold: dict[str, dict], preds: dict[str, dict]) -> EvalResult:
    res = EvalResult()
    for jid, g in gold.items():
        p = preds.get(str(jid))
        res.n += 1
        if not p or not p.get("ok", True):
            # 抽取失败：gold 全记为漏抽
            res.skill_gold += len(g.get("skills") or [])
            res.missed.update(g.get("skills") or [])
            res.details.append({"job_id": jid, "status": "missing_or_failed", "fields": {}})
            continue
        gs, ps = set(g.get("skills") or []), set(p.get("skills") or [])
        tp = gs & ps
        res.skill_tp += len(tp)
        res.skill_pred += len(ps)
        res.skill_gold += len(gs)
        res.missed.update(gs - ps)
        res.extra.update(ps - gs)
        res.hallucinated += len(p.get("unsupported_skills") or [])
        res.quote_missing += len(p.get("skills_without_quote") or [])

        row = {"job_id": jid, "status": "ok", "fields": {}}
        # education
        if g.get("education") is not None:
            res.field_correct["education"][1] += 1
            ok = _norm_edu(p.get("education")) == _norm_edu(g["education"])
            res.field_correct["education"][0] += int(ok)
            if not ok:
                row["fields"]["education"] = [p.get("education"), g["education"]]
        # role_family
        if g.get("role_family") is not None:
            res.field_correct["role_family"][1] += 1
            ok = p.get("role_family") == g["role_family"]
            res.field_correct["role_family"][0] += int(ok)
            if not ok:
                row["fields"]["role_family"] = [p.get("role_family"), g["role_family"]]
        # city
        if g.get("city") is not None:
            res.field_correct["city"][1] += 1
            ok = _norm_city(p.get("city")) == _norm_city(g["city"])
            res.field_correct["city"][0] += int(ok)
            if not ok:
                row["fields"]["city"] = [p.get("city"), g["city"]]
        # remote
        if g.get("remote") is not None:
            res.field_correct["remote"][1] += 1
            ok = (p.get("remote") or None) == (g["remote"] or None)
            res.field_correct["remote"][0] += int(ok)
            if not ok:
                row["fields"]["remote"] = [p.get("remote"), g["remote"]]
        # min_experience_years：允许 ±1
        if g.get("min_experience_years") is not None:
            res.field_correct["min_experience_years"][1] += 1
            pv = p.get("min_experience_years")
            ok = pv is not None and abs(int(pv) - int(g["min_experience_years"])) <= 1
            res.field_correct["min_experience_years"][0] += int(ok)
            if not ok:
                row["fields"]["min_experience_years"] = [pv, g["min_experience_years"]]
        # skill 差异明细
        if gs != ps:
            row["missed_skills"] = sorted(gs - ps)
            row["extra_skills"] = sorted(ps - gs)
        res.details.append(row)
    return res


def errors_dataframe(res: EvalResult) -> pd.DataFrame:
    rows = []
    for d in res.details:
        if d["status"] != "ok" or d["fields"] or d.get("missed_skills") or d.get("extra_skills"):
            rows.append({
                "job_id": d["job_id"], "status": d["status"],
                "field_errors": "; ".join(f"{k}: pred={v[0]} gold={v[1]}" for k, v in (d.get("fields") or {}).items()),
                "missed_skills": ";".join(d.get("missed_skills") or []),
                "extra_skills": ";".join(d.get("extra_skills") or []),
            })
    return pd.DataFrame(rows)


def format_report_table(metrics_list: list[tuple[str, dict]]) -> str:
    """把多组指标渲染成 markdown 表。metrics_list: [(name, summary_dict)]"""
    cols = ["skill_P", "skill_R", "skill_F1", "hallucination_rate", "quote_miss_rate",
            "education_acc", "role_family_acc", "city_acc", "remote_acc", "min_experience_years_acc"]
    head = "| 方案 | " + " | ".join(cols) + " |"
    sep = "|---|" + "---|" * len(cols)
    lines = [head, sep]
    for name, m in metrics_list:
        vals = []
        for c in cols:
            v = m.get(c)
            vals.append("-" if v is None else (f"{v:.3f}" if isinstance(v, float) else str(v)))
        lines.append(f"| {name} | " + " | ".join(vals) + " |")
    return "\n".join(lines)
