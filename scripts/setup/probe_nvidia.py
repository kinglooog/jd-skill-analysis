"""探测 NVIDIA 官方 CDN：获取 CUDA 12.4 redistrib 中 cudart / cublas 的 Windows 包，并测速。"""
import json
import time
import urllib.request

PROXY = "http://127.0.0.1:7897"
REDIST = "https://developer.download.nvidia.com/compute/cuda/redist/redistrib_12.4.1.json"
BASE = "https://developer.download.nvidia.com/compute/cuda/redist/"


def opener(proxy):
    h = [urllib.request.ProxyHandler({"http": proxy, "https": proxy})] if proxy else [urllib.request.ProxyHandler({})]
    return urllib.request.build_opener(*h)


def get_json(proxy):
    op = opener(proxy)
    with op.open(urllib.request.Request(REDIST, headers={"User-Agent": "Mozilla/5.0"}), timeout=30) as r:
        return json.load(r)


def measure(url, proxy, max_bytes=6 * 1024 * 1024, deadline=20):
    t0 = time.time()
    op = opener(proxy)
    r = op.open(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20)
    size = r.headers.get("Content-Length")
    got = 0
    while got < max_bytes and time.time() - t0 < deadline:
        c = r.read(256 * 1024)
        if not c:
            break
        got += len(c)
    return got, time.time() - t0, size


def comp_url(data, comp):
    entry = data[comp]["windows-x86_64"]
    rel = entry.get("relative_path") or entry.get("relative-path") or entry.get("path") or entry.get("archive-path")
    if not rel:
        raise KeyError(f"{comp}: keys={list(entry.keys())}")
    return rel if rel.startswith("http") else BASE + rel


if __name__ == "__main__":
    for proxy in (None, PROXY):
        tag = "proxy  " if proxy else "direct "
        try:
            data = get_json(proxy)
        except Exception as exc:  # noqa: BLE001
            print(f"ERR {tag} redistrib json: {str(exc)[:80]}")
            continue
        for comp in ("cuda_cudart", "libcublas", "libnvjitlink", "cuda_nvrtc"):
            url = comp_url(data, comp)
            try:
                got, dt, size = measure(url, proxy, max_bytes=4 * 1024 * 1024)
                print(f"OK  {tag} {comp:12s} {got / 1048576 / max(dt, 1e-6):6.2f} MB/s  size={int(size) / 1048576 if size else '?'} MB  {url.split('/')[-1]}")
            except Exception as exc:  # noqa: BLE001
                print(f"ERR {tag} {comp:12s} {str(exc)[:80]}")
