"""检查各下载源是否可达（环境搭建前的网络探测）。"""
import os
import time
import urllib.request

URLS = [
    "https://www.modelscope.cn",
    "https://mirrors.aliyun.com",
    "https://pypi.tuna.tsinghua.edu.cn/simple/",
    "https://download.pytorch.org/whl/cu128/",
    "https://mirrors.aliyun.com/pytorch-wheels/cu128/",
    "https://api.github.com/repos/ggml-org/llama.cpp/releases/latest",
    "https://github.com",
    "https://ollama.com",
    "https://hf-mirror.com",
    "https://www.kaggle.com",
]

if __name__ == "__main__":
    print("proxy env:", {k: v for k, v in os.environ.items() if "proxy" in k.lower()})
    for url in URLS:
        t = time.time()
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "curl/8"})
            resp = urllib.request.urlopen(req, timeout=12)
            print(f"{resp.status}  {time.time() - t:5.1f}s  {url}")
        except Exception as exc:  # noqa: BLE001
            print(f"ERR   {time.time() - t:5.1f}s  {url}  :: {str(exc)[:90]}")
