"""查询 llama.cpp 最新 release，列出 Windows CUDA 相关资产（主包 + cudart 包）。

用法：
    python list_llama_release.py            # 仅列出
    python list_llama_release.py --json     # 输出 JSON（供下载脚本使用）
"""
import json
import sys
import urllib.request

API = "https://api.github.com/repos/ggml-org/llama.cpp/releases/latest"


def latest():
    req = urllib.request.Request(API, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.load(resp)


def pick(assets):
    """挑出 Windows x64 CUDA 主包和 cudart 包。"""
    main, cudart = [], []
    for a in assets:
        name = a["name"].lower()
        if "win" not in name or "cuda" not in name:
            continue
        if "x64" not in name and "amd64" not in name:
            continue
        if name.startswith("cudart"):
            cudart.append(a)
        elif "llama-" in name and "bin" in name:
            main.append(a)
    return main, cudart


if __name__ == "__main__":
    rel = latest()
    main, cudart = pick(rel.get("assets", []))
    out = {"tag": rel["tag_name"], "main": main, "cudart": cudart}
    if "--json" in sys.argv:
        print(json.dumps(out, ensure_ascii=False))
    else:
        print("tag:", rel["tag_name"], " published:", rel.get("published_at"))
        for label, group in (("MAIN", main), ("CUDART", cudart)):
            print(f"-- {label}")
            for a in group:
                print(f"  {a['size'] / 1024 / 1024:8.1f} MB  {a['name']}")
                print(f"            {a['browser_download_url']}")
