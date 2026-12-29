"""bge-small-en-v1.5 编码：本地权重，设备 auto，结果缓存为 .npy。"""
import os
import time

import numpy as np
import pandas as pd

from ..common import abspath, get_logger

log = get_logger(__name__)
_MODEL = None
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
EMB_TEXT_VERSION = "v2"  # 编码文本格式变化时递增，避免复用旧缓存


def get_model(cfg: dict):
    """进程内复用同一个 SentenceTransformer 实例。"""
    global _MODEL
    if _model_is(cfg):
        return _MODEL
    import torch
    from sentence_transformers import SentenceTransformer

    device = cfg["embedding"]["device"]
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    path = abspath(cfg["embedding"]["model"])
    if not os.path.exists(os.path.join(path, "model.safetensors")):
        raise FileNotFoundError(f"embedding 模型不存在: {path}（先运行 scripts/setup/download_models.py）")
    _MODEL = SentenceTransformer(path, device=device)
    _MODEL.device_name = device
    _MODEL._cfg_path = cfg["embedding"]["model"]
    log.info("embedding 模型加载完成（%s, dim=%s）", device, _MODEL.get_embedding_dimension())
    return _MODEL


def _model_is(cfg: dict) -> bool:
    return _MODEL is not None and getattr(_MODEL, "_cfg_path", None) == cfg["embedding"]["model"]


def job_text(row) -> str:
    """编码文本：标题重复两次加强岗位信号；长描述跳过开头的公司模板（"About The Company"）取岗位内容段。

    真实数据里大公司 JD 前 700+ 字符是公司介绍，直接取前 1500 字符会让不同岗位的向量几乎相同。
    """
    title = str(row["title"])
    desc = str(row["description_clean"])
    body = desc if len(desc) < 2200 else desc[700:2200]
    return f"{title}. {title}. {body}"


def encode_jobs(df: pd.DataFrame, cfg: dict, cache_path: str | None = None, batch_size: int | None = None) -> np.ndarray:
    """编码 JD（title + 描述前 1500 字符），L2 归一化；结果按 job_id 顺序缓存。"""
    model = get_model(cfg)
    cache_path = abspath(cache_path or os.path.join(cfg["paths"]["processed"], f"embeddings_{EMB_TEXT_VERSION}.npy"))
    ids_path = cache_path + ".ids"
    ids = df["job_id"].astype(str).tolist()
    if os.path.exists(cache_path) and os.path.exists(ids_path) and open(ids_path, encoding="utf-8").read().split("\n")[:-1] == ids:
        vecs = np.load(cache_path)
        if vecs.shape[0] == len(df):
            log.info("复用向量缓存 %s %s", cache_path, vecs.shape)
            return vecs
    texts = [job_text(r) for _, r in df.iterrows()]
    t0 = time.time()
    bs = batch_size or int(cfg["embedding"]["batch_size"])
    vecs = model.encode(texts, batch_size=bs, normalize_embeddings=True, show_progress_bar=False).astype(np.float32)
    log.info("编码 %d 条，%.1f 秒（%.0f 条/s，device=%s）", len(texts), time.time() - t0, len(texts) / max(time.time() - t0, 1e-6), model.device_name)
    os.makedirs(os.path.dirname(cache_path), exist_ok=True)
    np.save(cache_path, vecs)
    with open(ids_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(ids) + "\n")
    return vecs


def encode_query(text: str, cfg: dict) -> np.ndarray:
    model = get_model(cfg)
    return model.encode([QUERY_PREFIX + text], normalize_embeddings=True, show_progress_bar=False)[0].astype(np.float32)
