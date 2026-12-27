"""下载并解压 llama.cpp Windows CUDA 预编译运行时到 runtime/llama.cpp/。

包含两个包（必须同一版本）：
  - llama-<tag>-bin-win-cuda-<ver>-x64.zip   主程序
  - cudart-llama-bin-win-cuda-<ver>-x64.zip  NVIDIA CUDA 运行库

用法：
    python download_runtime.py [--tag b13733] [--cuda 12.4]
"""
import json
import os
import sys
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from download_file import download  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUNTIME = os.path.join(ROOT, "runtime", "llama.cpp")
DL_DIR = os.path.join(ROOT, "runtime", "_downloads")
API = "https://api.github.com/repos/ggml-org/llama.cpp/releases/tags/{tag}"


def get_release(tag: str):
    req = urllib.request.Request(API.format(tag=tag), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def main():
    args = sys.argv[1:]
    tag = args[args.index("--tag") + 1] if "--tag" in args else "b13733"
    cuda = args[args.index("--cuda") + 1] if "--cuda" in args else "12.4"

    rel = get_release(tag)
    assets = {a["name"]: a for a in rel.get("assets", [])}
    main_name = f"llama-{tag}-bin-win-cuda-{cuda}-x64.zip"
    cudart_name = f"cudart-llama-bin-win-cuda-{cuda}-x64.zip"
    for name in (main_name, cudart_name):
        if name not in assets:
            raise SystemExit(f"asset not found: {name}\navailable: " + "\n  ".join(sorted(assets)))

    os.makedirs(DL_DIR, exist_ok=True)
    for name in (main_name, cudart_name):
        a = assets[name]
        dest = os.path.join(DL_DIR, name)
        if not os.path.exists(dest):
            download(a["browser_download_url"], dest, a["size"])
        print(f"[extract] {name}", flush=True)
        with zipfile.ZipFile(dest) as zf:
            zf.extractall(RUNTIME)

    server = os.path.join(RUNTIME, "llama-server.exe")
    if not os.path.exists(server):
        raise SystemExit(f"llama-server.exe not found under {RUNTIME}")
    print(f"[ok] {server}", flush=True)


if __name__ == "__main__":
    main()
