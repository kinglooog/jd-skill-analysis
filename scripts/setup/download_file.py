"""带断点续传的文件下载工具。

用法：
    python download_file.py <url> <dest_path> [--expected-size Bytes]

已存在的目标文件会从断点处继续下载（HTTP Range）。
"""
import os
import sys
import time
import urllib.request

CHUNK = 1024 * 1024
PROGRESS_EVERY = 64 * 1024 * 1024


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}TB"


def download(url: str, dest: str, expected_size: int | None = None, direct: bool = False) -> None:
    """direct=True 时显式绕过系统代理（Windows 上 urllib 默认会读注册表里的系统代理）。"""
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    tmp = dest + ".part"
    existing = os.path.getsize(tmp) if os.path.exists(tmp) else 0
    # 断点文件已经完整：直接转正，避免再发 Range 请求触发 416
    if existing and expected_size and existing == int(expected_size):
        os.replace(tmp, dest)
        print(f"[done] {dest}  {human(existing)} (resumed file already complete)", flush=True)
        return
    headers = {"User-Agent": "Mozilla/5.0"}
    if existing:
        headers["Range"] = f"bytes={existing}-"

    req = urllib.request.Request(url, headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({})) if direct else urllib.request.build_opener()
    try:
        resp = opener.open(req, timeout=60)
    except urllib.error.HTTPError as exc:
        if exc.code == 416 and existing:
            os.replace(tmp, dest)
            print(f"[done] {dest}  {human(existing)} (server returned 416, file complete)", flush=True)
            return
        raise
    with resp:
        # Range 响应的 Content-Range 形如 "bytes 704-774/774"，最后一段就是完整大小
        total = resp.headers.get("Content-Range", "").split("/")[-1] if existing else resp.headers.get("Content-Length")
        total = int(total) if total and total.isdigit() else None
        if expected_size and total is None:
            total = expected_size
        mode = "ab" if existing and resp.status == 206 else "wb"
        if mode == "wb":
            existing = 0
        done = existing
        last_report = done
        t0 = time.time()
        print(f"[start] {os.path.basename(dest)}  have={human(existing)}  total={human(total) if total else '?'}", flush=True)
        with open(tmp, mode) as fh:
            while True:
                chunk = resp.read(CHUNK)
                if not chunk:
                    break
                fh.write(chunk)
                done += len(chunk)
                if done - last_report >= PROGRESS_EVERY:
                    speed = (done - existing) / max(time.time() - t0, 1e-6)
                    pct = f" {done / total * 100:5.1f}%" if total else ""
                    print(f"  {human(done)}{pct}  {human(speed)}/s", flush=True)
                    last_report = done
    # 完整性校验：大小不符则保留 .part 供下次续传，绝不改名成"已完成"
    size = os.path.getsize(tmp)
    if (total and size != total) or (expected_size and size != expected_size):
        raise RuntimeError(f"incomplete download: {size} bytes, expected {total or expected_size} -> {tmp}")
    os.replace(tmp, dest)
    print(f"[done] {dest}  {human(os.path.getsize(dest))}", flush=True)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    exp = int(sys.argv[sys.argv.index("--expected-size") + 1]) if "--expected-size" in sys.argv else None
    download(sys.argv[1], sys.argv[2], exp)
