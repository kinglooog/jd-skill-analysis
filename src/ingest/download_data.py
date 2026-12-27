"""定位 / 解压 / 加载 Kaggle 数据集（LinkedIn Job Postings, arshkon）。

压缩包结构（兼容两种版本）：
  archive.zip
  ├── postings.csv                 # 新版：主文件在根目录（约 493MB，123,849 行 × 31 列）
  ├── companies/ jobs/ mappings/
或
  └── job_details/job_postings.csv # 旧版：主文件在 job_details/ 下
"""
import os
import zipfile

import pandas as pd

from ..common import abspath, get_logger

log = get_logger(__name__)
MAIN_NAMES = ("postings.csv", "job_postings.csv")


def ensure_extracted(raw_dir: str) -> str | None:
    """raw_dir 下若有 zip 且尚未解压，解压到 raw_dir/<zip 名>/；返回解压目录（无 zip 返回 None）。"""
    raw_dir = abspath(raw_dir)
    os.makedirs(raw_dir, exist_ok=True)
    # 已经解压过（任意子目录里有主文件）就不再解压
    for root, _, files in os.walk(raw_dir):
        if any(n in files for n in MAIN_NAMES):
            return root
    zips = [f for f in os.listdir(raw_dir) if f.lower().endswith(".zip")]
    if not zips:
        return None
    zp = os.path.join(raw_dir, zips[0])
    dest = os.path.join(raw_dir, os.path.splitext(zips[0])[0])
    if not os.path.exists(dest) or not any(f.endswith(".csv") for _, _, fs in os.walk(dest) for f in fs):
        log.info("解压 %s -> %s", zp, dest)
        with zipfile.ZipFile(zp) as zf:
            zf.extractall(dest)
    return dest


def find_postings_csv(raw_dir: str) -> str:
    """在 raw_dir（含解压目录）里找主文件。"""
    ensure_extracted(raw_dir)
    for root, _, files in os.walk(abspath(raw_dir)):
        for name in MAIN_NAMES:
            if name in files:
                return os.path.join(root, name)
    raise FileNotFoundError(f"{raw_dir} 下找不到 {MAIN_NAMES}，请先下载 Kaggle 数据集 zip 放到该目录")


def load_postings(raw_dir: str, nrows: int | None = None) -> pd.DataFrame:
    path = find_postings_csv(raw_dir)
    log.info("读取 %s", path)
    df = pd.read_csv(path, low_memory=False, nrows=nrows)
    df["job_id"] = df["job_id"].astype(str)
    return df


if __name__ == "__main__":
    print(find_postings_csv(input("raw dir: ").strip() or "data/raw"))
