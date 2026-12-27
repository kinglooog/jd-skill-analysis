"""下载并解压 llama.cpp Windows CUDA 预编译运行时到 runtime/llama.cpp/。

- 主程序：llama-<tag>-bin-win-cuda-<ver>-x64.zip（GitHub Releases，需能访问 GitHub 的网络）
- CUDA 运行库 DLL（cublas / cublasLt / cudart）**不在这里下**：
  GitHub 上的 cudart 包经常下不动，改用 download_cuda_runtime.py 从 NVIDIA 官方 CDN 直连获取。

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
DL = "https://github.com/ggml-org/llama.cpp/releases/download/{tag}/{name}"


def asset_urls(tag: str, cuda: str) -> dict[str, str]:
    """直接拼接发布文件的下载链接，不调用 GitHub API（匿名/代理出口 IP 容易触发 403 限流）。"""
    names = {
        "main": f"llama-{tag}-bin-win-cuda-{cuda}-x64.zip",
    }
    return {k: DL.format(tag=tag, name=n) for k, n in names.items()}


def main():
    args = sys.argv[1:]
    tag = args[args.index("--tag") + 1] if "--tag" in args else "b13733"
    cuda = args[args.index("--cuda") + 1] if "--cuda" in args else "12.4"

    urls = asset_urls(tag, cuda)
    os.makedirs(DL_DIR, exist_ok=True)
    for name in urls.values():
        dest = os.path.join(DL_DIR, name.split("/")[-1])
        if os.path.exists(dest):
            print(f"[skip] {os.path.basename(dest)} already exists", flush=True)
        else:
            download(name, dest)  # 未完成则从 .part 续传
        print(f"[extract] {os.path.basename(dest)}", flush=True)
        with zipfile.ZipFile(dest) as zf:
            zf.extractall(RUNTIME)

    server = os.path.join(RUNTIME, "llama-server.exe")
    if not os.path.exists(server):
        raise SystemExit(f"llama-server.exe not found under {RUNTIME}")
    print(f"[ok] {server}", flush=True)


if __name__ == "__main__":
    main()
