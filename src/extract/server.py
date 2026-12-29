"""llama-server 进程管理：启动 / 复用 / 关闭，健康检查。"""
import os
import subprocess
import time
import urllib.request

from ..common import abspath, get_logger, load_config

log = get_logger(__name__)


class LlamaServer:
    """按配置启动 llama-server；若端口上已有一个健康的实例则直接复用。"""

    def __init__(self, cfg: dict | None = None, n_parallel: int | None = None, use_gpu: bool | None = None,
                 port: int | None = None, ctx_size: int | None = None):
        self.cfg = cfg or load_config()
        llm = self.cfg["llm"]
        self.server_exe = abspath(self.cfg["paths"]["llama_server"])
        self.gguf = abspath(llm["gguf"])
        self.host = llm["host"]
        self.port = int(port or llm["port"])
        self.np = int(n_parallel or llm["n_parallel"])
        self.ctx_per_slot = int(ctx_size or llm["ctx_size"])
        if use_gpu is None:
            runtime_dir = os.path.dirname(self.server_exe)
            has_cuda = any(f.lower().startswith(("cublas", "cudart", "cudnn")) for f in os.listdir(runtime_dir)) if os.path.isdir(runtime_dir) else False
            use_gpu = has_cuda
        self.use_gpu = use_gpu
        self.proc: subprocess.Popen | None = None

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    def is_running(self) -> bool:
        try:
            urllib.request.urlopen(self.base_url + "/health", timeout=2)
            return True
        except Exception:  # noqa: BLE001
            return False

    def start(self, timeout: int = 180) -> str:
        if self.is_running():
            log.warning("端口 %s 已有 llama-server 在运行，直接复用（注意其并行度/上下文可能不同）", self.port)
            return self.base_url
        for p in (self.server_exe, self.gguf):
            if not os.path.exists(p):
                raise FileNotFoundError(f"缺少文件: {p}")
        total_ctx = self.ctx_per_slot * self.np  # -c 是总上下文，会被槽位平分
        args = [
            self.server_exe, "-m", self.gguf,
            "-ngl", "99" if self.use_gpu else "0",
            "-c", str(total_ctx), "-np", str(self.np),
            "--jinja", "-fa", "on", "--host", self.host, "--port", str(self.port),
        ]
        log_path = os.path.join(abspath("."), "logs", "llama_server.log")
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        log.info("启动 llama-server: %s", " ".join(args[1:]))
        logf = open(log_path, "a", encoding="utf-8")
        self.proc = subprocess.Popen(args, stdout=logf, stderr=subprocess.STDOUT)
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.proc.poll() is not None:
                raise RuntimeError(f"llama-server 启动失败（退出码 {self.proc.returncode}），见 {log_path}")
            if self.is_running():
                log.info("llama-server 就绪（%.1fs）: %s  mode=%s", time.time() - t0, self.base_url, "GPU" if self.use_gpu else "CPU")
                return self.base_url
            time.sleep(1)
        raise TimeoutError(f"llama-server {timeout}s 内未就绪，见 {log_path}")

    def stop(self) -> None:
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            log.info("llama-server 已关闭")

    def __enter__(self) -> str:
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()
