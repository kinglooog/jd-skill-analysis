"""LLM 抽取吞吐小压测：用接近真实长度的 JD（约 900 token 提示词）+ 8 路并行，估算 1 万条耗时。

用法：
    python scripts/setup/bench_llm.py [--n 48] [--np 8] [--concurrency 8]
"""
import argparse
import json
import os
import random
import subprocess
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import yaml
from pydantic import BaseModel, Field

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CFG = yaml.safe_load(open(os.path.join(ROOT, "config", "config.yaml"), encoding="utf-8"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SKILLS = ["Python", "SQL", "Tableau", "Excel", "Spark", "Airflow", "AWS", "Snowflake", "Power BI", "dbt", "Kubernetes", "Java"]
ROLES = ["Data Analyst", "Data Engineer", "Software Engineering", "Data Science / ML"]
CITIES = ["New York, NY", "San Francisco, CA", "Austin, TX", "Chicago, IL", "Seattle, WA", "Boston, MA"]

FILLER = [
    "You will partner with stakeholders across product, marketing and finance to translate business questions into analyses.",
    "The team owns pipelines that process terabytes of data every day and powers dashboards used by leadership.",
    "We offer competitive compensation, equity, health benefits and a flexible hybrid working arrangement.",
    "You will participate in design reviews, mentor junior colleagues and contribute to our internal tooling.",
    "Our stack runs on cloud infrastructure with infrastructure as code and continuous integration.",
    "Candidates should be comfortable owning projects end to end and communicating results to non-technical audiences.",
    "We value curiosity, clear written communication and a bias toward measurable impact.",
    "Experience working with cross-functional teams in a fast-paced environment is strongly preferred.",
]


def make_jd(rng: random.Random, idx: int) -> str:
    role = rng.choice(ROLES)
    city = rng.choice(CITIES)
    skills = rng.sample(SKILLS, 5)
    years = rng.choice([1, 2, 3, 4, 5])
    bullets = [
        f"Build and maintain {rng.choice(['dashboards', 'data pipelines', 'reports', 'models'])} using {', '.join(skills[:3])}.",
        f"Collaborate with engineering to improve data quality and instrumentation for {rng.choice(['web', 'mobile', 'sales'])} data.",
        f"Design experiments and analyze results to inform product decisions with {skills[3]} and {skills[4]}.",
        "Write clean, tested code and document processes for the broader team.",
    ]
    desc = " ".join(rng.choice(FILLER) for _ in range(26))  # 约 500 词 ≈ 650 token
    body = (
        f"About the role\nWe are looking for a {role.lower()} to join our team in {city}. "
        f"This position requires {years}+ years of professional experience.\n\n"
        f"Responsibilities\n- " + "\n- ".join(bullets) + "\n\n"
        f"Requirements\n- Proficiency with {', '.join(skills)}.\n- Bachelor's degree in a related field or equivalent experience.\n\n"
        f"About us\n{desc}"
    )
    return json.dumps({"job_id": f"bench-{idx}", "title": f"{role} (Senior)", "location": city, "description": body})


from typing import Literal

Role = Literal["Data Analyst", "Data Engineer", "Software Engineering", "Data Science / ML", "Other"]
Skill = Literal["Python", "SQL", "Tableau", "Excel", "Spark", "Airflow", "AWS", "Snowflake", "Power BI", "dbt", "Kubernetes", "Java"]


class BenchExtraction(BaseModel):
    role_family: Role | None
    skills: list[Skill]
    min_experience_years: int | None = Field(None, ge=0, le=20)
    city: str | None = None


# 用 Pydantic 生成 JSON Schema：llama.cpp 不接受 "type": ["string","null"] 这类数组写法
SCHEMA = BenchExtraction.model_json_schema()


def start_server(np_: int):
    server = os.path.join(ROOT, CFG["paths"]["llama_server"])
    gguf = os.path.join(ROOT, CFG["llm"]["gguf"])
    port = int(CFG["llm"]["port"])
    log = open(os.path.join(ROOT, "logs", "llama_server_bench.log"), "w", encoding="utf-8")
    # llama.cpp 的 -c 是总上下文，会平分给 -np 个槽位；这里保证每槽位 ctx_size
    total_ctx = int(CFG["llm"]["ctx_size"]) * np_
    proc = subprocess.Popen([server, "-m", gguf, "-ngl", "99", "-c", str(total_ctx), "-np", str(np_), "--jinja", "-fa", "on",
                             "--host", CFG["llm"]["host"], "--port", str(port)], stdout=log, stderr=subprocess.STDOUT)
    base = f"http://{CFG['llm']['host']}:{port}"
    for _ in range(120):
        try:
            urllib.request.urlopen(base + "/health", timeout=2)
            return proc, base
        except Exception:
            if proc.poll() is not None:
                raise SystemExit("llama-server 启动失败，见 logs/llama_server_bench.log")
            time.sleep(1)
    raise SystemExit("llama-server 未就绪")


def one(base: str, payload: str) -> dict:
    body = {
        "model": "local",
        "messages": [
            {"role": "system", "content": "Extract fields from the job posting. Use only values stated in the text; use null when not stated. Return JSON only."},
            {"role": "user", "content": payload},
        ],
        "temperature": 0,
        "max_tokens": 256,
        "response_format": {"type": "json_schema", "json_schema": {"name": "extraction", "strict": True, "schema": SCHEMA}},
        "chat_template_kwargs": {"enable_thinking": False},
    }
    req = urllib.request.Request(base + "/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            out = json.load(r)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"HTTP {exc.code}: {exc.read().decode(errors='replace')[:800]}") from None
    dt = time.time() - t
    json.loads(out["choices"][0]["message"]["content"])  # 必须是合法 JSON
    u = out["usage"]
    return {"latency": dt, "prompt_tokens": u["prompt_tokens"], "completion_tokens": u["completion_tokens"]}


def vram_sampler(stop: threading.Event, peak: list):
    while not stop.is_set():
        try:
            out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5).stdout.strip()
            peak.append(int(out.splitlines()[0]))
        except Exception:
            pass
        time.sleep(0.5)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=48)
    ap.add_argument("--np", type=int, default=8)
    ap.add_argument("--concurrency", type=int, default=8)
    a = ap.parse_args()

    rng = random.Random(42)
    jds = [make_jd(rng, i) for i in range(a.n)]
    proc, base = start_server(a.np)
    stop, peak = threading.Event(), []
    th = threading.Thread(target=vram_sampler, args=(stop, peak), daemon=True)
    th.start()
    try:
        t0 = time.time()
        with ThreadPoolExecutor(max_workers=a.concurrency) as ex:
            results = list(ex.map(lambda j: one(base, j), jds))
        total = time.time() - t0
    finally:
        stop.set()
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()

    lat = sorted(r["latency"] for r in results)
    pt = sum(r["prompt_tokens"] for r in results) / len(results)
    ct = sum(r["completion_tokens"] for r in results) / len(results)
    print(f"n={a.n}  np={a.np}  concurrency={a.concurrency}")
    print(f"avg prompt_tokens={pt:.0f}  avg completion_tokens={ct:.0f}")
    print(f"per-request latency: p50={lat[len(lat) // 2]:.2f}s  p90={lat[int(len(lat) * 0.9)]:.2f}s  mean={sum(lat) / len(lat):.2f}s")
    print(f"throughput: {a.n / total:.2f} req/s  ({total:.1f}s total)")
    print(f"estimated time for 10,000 JDs: {10000 / (a.n / total) / 3600:.2f} h")
    print(f"peak VRAM: {max(peak) if peak else '?'} MiB")
