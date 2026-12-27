"""下载项目所需的本地模型：
  - Qwen3.5-0.8B Q8_0 GGUF（LLM，约 774MB）
  - BAAI/bge-small-en-v1.5（Embedding，约 130MB）

全部走魔搭（ModelScope）直链，支持断点续传。
"""
import concurrent.futures
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from download_file import download  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
MODELS = os.path.join(ROOT, "models")

MS = "https://www.modelscope.cn/models/{repo}/resolve/master/{path}"

LLM_FILES = [
    # 大小以服务器 Content-Length 为准（不要写近似值，否则完整性校验会误报）
    ("unsloth/Qwen3.5-0.8B-GGUF", "Qwen3.5-0.8B-Q8_0.gguf", None),
]

BGE_REPO = "BAAI/bge-small-en-v1.5"
BGE_FILES = [
    "1_Pooling/config.json",
    "config.json",
    "config_sentence_transformers.json",
    "modules.json",
    "model.safetensors",
    "sentence_bert_config.json",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.txt",
]


def fetch(repo: str, path: str, dest_dir: str, size: int | None = None):
    dest = os.path.join(dest_dir, path.replace("/", os.sep))
    if os.path.exists(dest):
        print(f"[skip] {dest} already exists", flush=True)
        return dest
    download(MS.format(repo=repo, path=path), dest, int(size) if size else None)
    return dest


def main():
    llm_dir = os.path.join(MODELS, "Qwen3.5-0.8B-GGUF")
    bge_dir = os.path.join(MODELS, "bge-small-en-v1.5")

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(fetch, repo, path, llm_dir, size) for repo, path, size in LLM_FILES]
        futs += [ex.submit(fetch, BGE_REPO, path, bge_dir) for path in BGE_FILES]
        for fut in concurrent.futures.as_completed(futs):
            fut.result()
    print("[all done]", flush=True)


if __name__ == "__main__":
    main()
