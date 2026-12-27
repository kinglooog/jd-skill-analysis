"""对比直连 vs 代理（127.0.0.1:7897）的下载速度，每个 URL 最多读 8MB 或 15 秒。"""
import sys
import time
import urllib.request

PROXY = "http://127.0.0.1:7897"
URLS = [
    ("github llama.zip", "https://github.com/ggml-org/llama.cpp/releases/download/b13733/llama-b13733-bin-win-cuda-12.4-x64.zip"),
    ("github gh.msi", "https://github.com/cli/cli/releases/download/v2.108.0/gh_2.108.0_windows_amd64.msi"),
    ("pytorch torch whl", "https://download.pytorch.org/whl/cu128/torch-2.11.0%2Bcu128-cp312-cp312-win_amd64.whl"),
    ("modelscope bge", "https://www.modelscope.cn/models/BAAI/bge-small-en-v1.5/resolve/master/model.safetensors"),
    ("aliyun pypi", "https://mirrors.aliyun.com/pypi/simple/pandas/"),
]


def probe(url: str, proxy: str | None, max_bytes: int = 8 * 1024 * 1024, deadline: float = 15.0):
    t0 = time.time()
    handlers = [urllib.request.ProxyHandler({"http": proxy, "https": proxy})] if proxy else [urllib.request.ProxyHandler({})]
    opener = urllib.request.build_opener(*handlers)
    resp = opener.open(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=12)
    total = resp.headers.get("Content-Length")
    got = 0
    while got < max_bytes and time.time() - t0 < deadline:
        chunk = resp.read(min(256 * 1024, max_bytes - got))
        if not chunk:
            break
        got += len(chunk)
    return got, time.time() - t0, total


if __name__ == "__main__":
    modes = [None, PROXY] if "--both" in sys.argv else [PROXY]
    if "--direct" in sys.argv:
        modes = [None]
    deadline = float(sys.argv[sys.argv.index("--deadline") + 1]) if "--deadline" in sys.argv else 15.0
    if "--only" in sys.argv:
        key = sys.argv[sys.argv.index("--only") + 1]
        URLS = [u for u in URLS if key in u[0]]
    for label, url in URLS:
        for proxy in modes:
            t0 = time.time()
            tag = "proxy  " if proxy else "direct "
            try:
                got, dt, total = probe(url, proxy, deadline=deadline)
                size = f"{int(total) / 1048576:.0f}MB" if total else "?"
                print(f"OK   {tag} {label:18s} {got / 1048576 / max(dt, 1e-6):7.2f} MB/s  size={size}", flush=True)
            except Exception as exc:  # noqa: BLE001
                print(f"ERR  {tag} {label:18s} {time.time() - t0:5.1f}s  {str(exc)[:70]}", flush=True)
