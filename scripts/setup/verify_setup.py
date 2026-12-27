"""环境验收：一键检查 torch、Embedding、Chroma、llama-server（JSON Schema 约束输出）。

用法：
    python scripts/setup/verify_setup.py [--skip-llm] [--require-cuda]

全部通过会打印 [ALL OK]。
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

import yaml

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
CFG = yaml.safe_load(open(os.path.join(ROOT, "config", "config.yaml"), encoding="utf-8"))


def ok(msg):
    print(f"[ok]   {msg}", flush=True)


def fail(msg):
    print(f"[FAIL] {msg}", flush=True)


def pick_device():
    import torch

    dev = CFG["embedding"]["device"]
    if dev == "auto":
        return "cuda" if torch.cuda.is_available() else "cpu"
    return dev


def check_torch():
    import torch

    cuda = torch.cuda.is_available()
    print(f"torch {torch.__version__}  cuda_available={cuda}")
    if "--require-cuda" in sys.argv and not cuda:
        fail("要求 CUDA 版 torch，但当前不可用")
        return False
    if cuda:
        ok(f"GPU: {torch.cuda.get_device_name(0)}")
    else:
        ok("torch（CPU 版）可用；embedding 将在 CPU 上运行")
    return True


_EMBED_MODEL = None


def embed_model():
    global _EMBED_MODEL
    if _EMBED_MODEL is None:
        from sentence_transformers import SentenceTransformer

        path = os.path.join(ROOT, CFG["embedding"]["model"])
        if not os.path.exists(os.path.join(path, "model.safetensors")):
            raise FileNotFoundError(f"embedding 模型不存在: {path}")
        _EMBED_MODEL = SentenceTransformer(path, device=pick_device())
    return _EMBED_MODEL


def check_embedding():
    model = embed_model()
    vecs = model.encode(["data analyst with SQL and Tableau", "senior data engineer, Spark, Airflow", "banana bread recipe"])
    sims = model.similarity(vecs[0], vecs[1:]).flatten().tolist()
    print(f"embedding dim={vecs.shape[1]}  sim(analyst,engineer)={sims[0]:.3f}  sim(analyst,banana)={sims[1]:.3f}")
    if not (sims[0] > sims[1]):
        fail("embedding 相似度不合理")
        return False
    ok(f"bge-small-en-v1.5 可用（device={pick_device()}）")
    return True


def check_chroma():
    import chromadb

    model = embed_model()
    docs = ["SQL and Tableau analyst job", "Spark and Airflow data engineer job", "banana bread"]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:  # Windows 下 Chroma 仍占用文件句柄
        client = chromadb.PersistentClient(path=tmp)
        # embedding_function=None：向量由我们自己算，避免 Chroma 联网下载默认模型
        col = client.get_or_create_collection("verify", metadata={"hnsw:space": "cosine"}, embedding_function=None)
        col.add(ids=["1", "2", "3"], embeddings=model.encode(docs).tolist(),
                documents=docs, metadatas=[{"city": "NYC"}, {"city": "SF"}, {"city": "LA"}])
        res = col.query(query_embeddings=model.encode(["data analyst SQL"]).tolist(), n_results=2, where={"city": "NYC"})
        top = res["ids"][0][0]
        print("chroma top:", top, "dist:", round(res["distances"][0][0], 3))
        if top != "1":
            fail("chroma 检索结果不符合预期")
            return False
    ok(f"chromadb {chromadb.__version__} 可用（持久化 + 元数据过滤 + 自定义向量）")
    return True


def check_llm():
    gguf = os.path.join(ROOT, CFG["llm"]["gguf"])
    server = os.path.join(ROOT, CFG["paths"]["llama_server"])
    for p, name in ((gguf, "GGUF"), (server, "llama-server.exe")):
        if not os.path.exists(p):
            fail(f"{name} 不存在: {p}")
            return False

    port = int(CFG["llm"]["port"])
    log_path = os.path.join(ROOT, "logs", "llama_server_verify.log")
    os.makedirs(os.path.dirname(log_path), exist_ok=True)
    # 没有 cudart 包（cublas/cudart/cudnn DLL）时 CUDA 后端起不来，退回 CPU 模式做功能验证
    runtime_dir = os.path.dirname(server)
    has_cuda = any(f.lower().startswith(("cublas", "cudart", "cudnn")) for f in os.listdir(runtime_dir))
    ngl = str(CFG["llm"]["n_gpu_layers"]) if has_cuda else "0"
    print(f"llama-server mode: {'GPU' if has_cuda else 'CPU（未找到 CUDA 运行库 cudart 包）'}  ngl={ngl}")
    log = open(log_path, "w", encoding="utf-8")
    proc = subprocess.Popen(
        [server, "-m", gguf, "-ngl", ngl, "-c", "1024", "-np", "1", "--jinja", "-fa", "on",
         "--host", CFG["llm"]["host"], "--port", str(port)],
        stdout=log, stderr=subprocess.STDOUT,
    )
    try:
        base = f"http://{CFG['llm']['host']}:{port}"
        for _ in range(120):
            try:
                urllib.request.urlopen(base + "/health", timeout=2)
                break
            except Exception:
                if proc.poll() is not None:
                    fail("llama-server 启动即退出，见 " + log_path)
                    return False
                time.sleep(1)
        else:
            fail("llama-server 120 秒内未就绪，见 " + log_path)
            return False

        from openai import OpenAI
        from pydantic import BaseModel, ValidationError

        class Extraction(BaseModel):
            role_family: str
            skills: list[str]
            min_experience_years: int | None
            city: str | None

        schema = Extraction.model_json_schema()
        schema["properties"]["role_family"]["enum"] = ["Data Analyst", "Data Engineer", "Other"]
        schema["properties"]["skills"]["items"]["enum"] = ["Python", "SQL", "Tableau", "Excel", "Spark", "Airflow"]
        client = OpenAI(base_url=base + "/v1", api_key="EMPTY")
        t = time.time()
        resp = client.chat.completions.create(
            model="local",
            messages=[
                {"role": "system", "content": "Extract fields from the job posting. Use only values stated in the text; use null when not stated. Return JSON only."},
                {"role": "user", "content": "We are hiring a Data Analyst in New York. You need 3 years of experience, strong SQL and Tableau skills, and Excel."},
            ],
            temperature=0,
            max_tokens=128,
            extra_body={
                "response_format": {"type": "json_schema", "json_schema": {"name": "extraction", "strict": True, "schema": schema}},
                "chat_template_kwargs": {"enable_thinking": False},
            },
        )
        dt = time.time() - t
        content = resp.choices[0].message.content or ""
        data = json.loads(content)
        parsed = Extraction.model_validate(data)
        usage = resp.usage
        print(f"llm output: {content}")
        print(f"llm timing: {dt:.2f}s  prompt_tokens={usage.prompt_tokens}  completion_tokens={usage.completion_tokens}")
        if parsed.role_family != "Data Analyst" or parsed.min_experience_years != 3:
            fail("llm 抽取字段不符合预期")
            return False
        ok("llama-server + JSON Schema 约束解码可用" + ("" if has_cuda else "（CPU 模式）"))
        return True
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.close()


if __name__ == "__main__":
    results = [check_torch(), check_embedding(), check_chroma()]
    if "--skip-llm" not in sys.argv:
        results.append(check_llm())
    print("[ALL OK]" if all(results) else "[SOME CHECKS FAILED]", flush=True)
    sys.exit(0 if all(results) else 1)
