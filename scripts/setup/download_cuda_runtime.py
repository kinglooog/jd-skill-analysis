"""从 NVIDIA 官方 CDN 直连下载 CUDA 运行库 DLL，供 llama.cpp 的 ggml-cuda.dll 使用。

不走 GitHub、不走代理（developer.download.nvidia.com 国内可直连）。
下载 CUDA 12.4 redistrib 中的 cuda_cudart / libcublas / libnvjitlink，校验 sha256，
只解压 bin/ 下的 DLL 到 runtime/llama.cpp/。

用法：
    python scripts/setup/download_cuda_runtime.py [--version 12.4.1]
"""
import hashlib
import json
import os
import sys
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from download_file import download  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUNTIME = os.path.join(ROOT, "runtime", "llama.cpp")
DL_DIR = os.path.join(ROOT, "runtime", "_downloads", "nvidia")
BASE = "https://developer.download.nvidia.com/compute/cuda/redist/"
COMPONENTS = ["cuda_cudart", "libcublas", "libnvjitlink"]
WANTED = {"cudart64_12.dll", "cublas64_12.dll", "cublasLt64_12.dll", "nvjitlink.dll"}

DIRECT = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 显式禁用系统代理


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    args = sys.argv[1:]
    ver = args[args.index("--version") + 1] if "--version" in args else "12.4.1"
    with DIRECT.open(urllib.request.Request(f"{BASE}redistrib_{ver}.json", headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
        meta = json.load(r)

    os.makedirs(DL_DIR, exist_ok=True)
    for comp in COMPONENTS:
        entry = meta[comp]["windows-x86_64"]
        url = BASE + entry["relative_path"]
        dest = os.path.join(DL_DIR, url.split("/")[-1])
        if not os.path.exists(dest):
            download(url, dest, int(entry["size"]), direct=True)
        actual = sha256(dest)
        if actual != entry["sha256"]:
            os.remove(dest)
            raise SystemExit(f"sha256 mismatch for {comp}: {actual} != {entry['sha256']}，已删除，请重跑")
        print(f"[extract] {comp}", flush=True)
        with zipfile.ZipFile(dest) as zf:
            for name in zf.namelist():
                base = os.path.basename(name)
                if "/bin/" in name and base in WANTED:
                    with zf.open(name) as src, open(os.path.join(RUNTIME, base), "wb") as dst:
                        dst.write(src.read())
                    print(f"  -> {base}", flush=True)

    missing = [d for d in WANTED if not os.path.exists(os.path.join(RUNTIME, d))]
    if missing:
        raise SystemExit(f"缺少 DLL: {missing}")
    print("[ok] CUDA runtime DLLs ready:", ", ".join(sorted(WANTED)), flush=True)


if __name__ == "__main__":
    main()
