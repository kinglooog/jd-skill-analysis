"""串行安装队列（省带宽：一次只下一件事）。

顺序：
  1. 等待模型下载完成（Qwen GGUF + bge）
  2. 下载 llama.cpp Windows CUDA 运行时（GitHub，优先走代理，失败自动直连重试）
  3. pip 安装 CPU 版 torch，再安装 requirements.txt

断了网直接重新运行本脚本即可，已完成的步骤会跳过，未完成的文件从断点续传。

用法：
    python scripts/setup/setup_queue.py [--proxy http://127.0.0.1:7897] [--skip-pip]
"""
import os
import subprocess
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PY = os.path.join(ROOT, ".venv", "Scripts", "python.exe")
LOG_PATH = os.path.join(ROOT, "logs", "setup_queue.log")
LOG = open(LOG_PATH, "a", encoding="utf-8", buffering=1)

DONE = [
    # (路径, 最小字节数)：两者都满足才算模型就绪，防止半截文件被当成完成
    (os.path.join(ROOT, "models", "Qwen3.5-0.8B-GGUF", "Qwen3.5-0.8B-Q8_0.gguf"), 800_000_000),
    (os.path.join(ROOT, "models", "bge-small-en-v1.5", "model.safetensors"), 130_000_000),
]
SERVER = os.path.join(ROOT, "runtime", "llama.cpp", "llama-server.exe")
PYPI = "https://mirrors.aliyun.com/pypi/simple/"


def log(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    print(line, flush=True)
    LOG.write(line + "\n")


def with_proxy(proxy):
    env = dict(os.environ)
    if proxy:
        env["HTTPS_PROXY"] = env["HTTP_PROXY"] = proxy
    else:
        env.pop("HTTPS_PROXY", None)
        env.pop("HTTP_PROXY", None)
    return env


def run(cmd, env):
    log("RUN " + cmd)
    return subprocess.run(cmd, shell=True, env=env, stdout=LOG, stderr=subprocess.STDOUT).returncode


def _models_ready():
    return all(os.path.exists(p) and os.path.getsize(p) >= n for p, n in DONE)


def step_wait_models(timeout=3 * 3600):
    t0 = time.time()
    while not _models_ready():
        if time.time() - t0 > timeout:
            log("等待模型超时，请先运行 download_models.py")
            return False
        time.sleep(15)
    log("模型文件就绪")
    return True


def step_runtime(proxy):
    if os.path.exists(SERVER):
        log("llama-server.exe 已存在，跳过")
        return True
    attempts = [proxy, proxy, None] if proxy else [None, None]
    for i, p in enumerate(attempts, 1):
        if run(f'"{PY}" "{os.path.join(ROOT, "scripts", "setup", "download_runtime.py")}"', with_proxy(p)) == 0 and os.path.exists(SERVER):
            log("llama.cpp 主程序就绪")
            break
        log(f"主程序下载第 {i} 次失败，15 秒后重试（已下载部分会续传）")
        time.sleep(15)
    else:
        return False
    # CUDA 运行库从 NVIDIA CDN 直连（不走代理）
    if run(f'"{PY}" "{os.path.join(ROOT, "scripts", "setup", "download_cuda_runtime.py")}"', with_proxy(None)) == 0:
        log("CUDA 运行库 DLL 就绪")
        return True
    log("CUDA 运行库下载失败（llama-server 可退回 CPU 模式）")
    return False


def step_pip():
    if run(f'"{PY}" -m pip install torch -i {PYPI}', with_proxy(None)) != 0:
        return False
    if run(f'"{PY}" -m pip install -r "{os.path.join(ROOT, "requirements.txt")}" -i {PYPI}', with_proxy(None)) != 0:
        return False
    return True


if __name__ == "__main__":
    args = sys.argv[1:]
    proxy = args[args.index("--proxy") + 1] if "--proxy" in args else "http://127.0.0.1:7897"
    if "--no-proxy" in args:
        proxy = None
    log("==== 队列开始 ====")
    ok_models = step_wait_models()
    ok_runtime = step_runtime(proxy)
    ok_pip = True if "--skip-pip" in args else step_pip()
    log(f"==== 队列结束：models={ok_models} runtime={ok_runtime} pip={ok_pip} ====")
