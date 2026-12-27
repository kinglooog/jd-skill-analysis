"""带总时限的测速：每个 URL 最多读 8MB 或 15 秒，输出实际速度。"""
import time
import urllib.request

LLAMA = "ggml-org/llama.cpp/releases/download/b13733/llama-b13733-bin-win-cuda-12.4-x64.zip"
GH_MSI = "cli/cli/releases/download/v2.108.0/gh_2.108.0_windows_amd64.msi"

URLS = [
    ("llama: bgithub.xyz", f"https://bgithub.xyz/{LLAMA}"),
    ("llama: ghproxy.cc", f"https://ghproxy.cc/https://github.com/{LLAMA}"),
    ("llama: ghfast.top", f"https://ghfast.top/https://github.com/{LLAMA}"),
    ("gh: github direct", f"https://github.com/{GH_MSI}"),
    ("ollama: setup.exe", "https://ollama.com/download/OllamaSetup.exe"),
]


def probe(url: str, max_bytes: int = 8 * 1024 * 1024, deadline: float = 15.0):
    t0 = time.time()
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    resp = urllib.request.urlopen(req, timeout=10)
    total = resp.headers.get("Content-Length")
    got = 0
    while got < max_bytes and time.time() - t0 < deadline:
        chunk = resp.read(min(256 * 1024, max_bytes - got))
        if not chunk:
            break
        got += len(chunk)
    dt = time.time() - t0
    return got, dt, total


if __name__ == "__main__":
    for label, url in URLS:
        t0 = time.time()
        try:
            got, dt, total = probe(url)
            size = f"{int(total) / 1048576:.1f}MB" if total else "?"
            print(f"OK   {label:24s} {got / 1048576 / max(dt, 1e-6):7.2f} MB/s  got={got / 1048576:5.1f}MB in {dt:4.1f}s  size={size}", flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f"ERR  {label:24s} {time.time() - t0:5.1f}s  {str(exc)[:80]}", flush=True)
