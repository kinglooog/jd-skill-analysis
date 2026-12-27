"""列出魔搭（ModelScope）仓库里的文件及大小，用于确定要下载的 GGUF / 模型文件名。"""
import json
import sys
import urllib.parse
import urllib.request

REPOS = [
    "unsloth/Qwen3.5-0.8B-GGUF",
    "Qwen/Qwen3.5-0.8B-GGUF",
    "BAAI/bge-small-en-v1.5",
]


def list_files(repo: str):
    api = (
        "https://www.modelscope.cn/api/v1/models/"
        + urllib.parse.quote(repo, safe="/")
        + "/repo/files?Revision=master&Recursive=true"
    )
    req = urllib.request.Request(api, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = json.load(resp)
    return (data.get("Data") or {}).get("Files") or []


if __name__ == "__main__":
    repos = sys.argv[1:] or REPOS
    for repo in repos:
        print(f"== {repo}")
        try:
            for f in list_files(repo):
                if f.get("Type") == "tree":
                    continue
                size = f.get("Size") or 0
                print(f"  {size / 1024 / 1024:9.1f} MB  {f.get('Path')}")
        except Exception as exc:  # noqa: BLE001
            print(f"  ERROR: {exc}")
