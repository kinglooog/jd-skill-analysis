"""通用工具：配置加载、路径、日志、随机种子。"""
import logging
import os
import random
import sys

import yaml

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

_CFG = None


def load_config(path: str | None = None) -> dict:
    """读取 config/config.yaml（进程内缓存）。"""
    global _CFG
    if _CFG is not None and path is None:
        return _CFG
    cfg_path = path or os.path.join(ROOT, "config", "config.yaml")
    with open(cfg_path, encoding="utf-8") as fh:
        _CFG = yaml.safe_load(fh)
    return _CFG


def abspath(rel: str) -> str:
    return rel if os.path.isabs(rel) else os.path.join(ROOT, rel)


def get_logger(name: str, level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s", "%H:%M:%S"))
        logger.addHandler(handler)
        logger.setLevel(level)
        logger.propagate = False
    return logger


def set_seed(seed: int) -> None:
    random.seed(seed)
    try:
        import numpy as np

        np.random.seed(seed)
    except Exception:  # noqa: BLE001
        pass


def ensure_dirs(cfg: dict) -> None:
    for key in ("raw_data", "processed", "vectorstore", "eval", "outputs"):
        os.makedirs(abspath(cfg["paths"][key]), exist_ok=True)
    os.makedirs(os.path.join(ROOT, "logs"), exist_ok=True)
