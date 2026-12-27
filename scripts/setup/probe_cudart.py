"""探测 cudart 包：大小、代理/直连是否可达。"""
import time
import urllib.request

URL = "https://github.com/ggml-org/llama.cpp/releases/download/b13733/cudart-llama-bin-win-cuda-12.4-x64.zip"
PROXY = "http://127.0.0.1:7897"

for label, proxy in (("proxy", PROXY), ("direct", None)):
    t = time.time()
    try:
        handlers = [urllib.request.ProxyHandler({"http": proxy, "https": proxy})] if proxy else [urllib.request.ProxyHandler({})]
        opener = urllib.request.build_opener(*handlers)
        resp = opener.open(urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"}), timeout=20)
        size = resp.headers.get("Content-Length")
        got = 0
        while got < 2 * 1024 * 1024 and time.time() - t < 20:
            c = resp.read(256 * 1024)
            if not c:
                break
            got += len(c)
        dt = time.time() - t
        print(f"OK   {label:6s} size={int(size) / 1048576 if size else '?'} MB  speed={got / 1048576 / max(dt, 1e-6):.2f} MB/s  host={resp.geturl().split('/')[2]}", flush=True)
    except Exception as exc:  # noqa: BLE001
        print(f"ERR  {label:6s} {time.time() - t:5.1f}s {str(exc)[:100]}", flush=True)
