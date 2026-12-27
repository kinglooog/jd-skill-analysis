# 招聘 JD 技能需求分析与个性化查询系统

基于本地小模型（Qwen3.5-0.8B）与向量数据库（Chroma）的招聘 JD 结构化抽取、技能需求分析与个性化技能建议。

- 课程：大数据应用综合实习 II
- 文档：[需求文档](docs/需求文档.md) · [小模型选型调研](docs/小模型选型调研.md)

## 功能

1. **JD 结构化抽取**：用本地 0.8B 模型（llama.cpp，JSON Schema 约束解码、关闭思考）从招聘 JD 中抽取岗位族、技能、学历、经验、薪资、城市
2. **抽取质量评测**：人工 gold 集 + 关键词基线，计算 P/R/F1 与幻觉率，做约束解码/few-shot/技能词表消融
3. **向量数据库**：bge-small embedding + Chroma，做相似 JD 去重与相似岗位检索
4. **业务分析**：技能需求榜、技能组合、薪资分布、城市差异
5. **可视化看板 + 个性化查询**：输入城市/岗位/学历/年限/已有技能，输出需要掌握的技能、薪资参考、差距清单与相似真实 JD

## 环境要求

- Windows 11，NVIDIA 显卡（≥ 6GB 显存），驱动支持 CUDA 12.4
- Python 3.12（不依赖 conda 环境）

## 快速开始

```powershell
# 1. 创建并激活虚拟环境
python -m venv .venv
.venv\Scripts\activate

# 2. 安装依赖（torch 需 CUDA 版）
pip install torch --index-url https://download.pytorch.org/whl/cu128
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple

# 3. 下载模型（魔搭）与 llama.cpp 运行时（GitHub）
python scripts\setup\download_models.py
python scripts\setup\download_runtime.py

# 4. 环境验收
python scripts\setup\verify_setup.py
```

## 数据

数据集：LinkedIn Job Postings（Kaggle）。下载脚本见 `scripts/ingest/`（待补充），原始数据放在 `data/raw/`，不入库。

## 运行

（待补充：抽取、评测、分析、看板的运行命令）

## 目录结构

见 [需求文档 - 5.4 目录结构](docs/需求文档.md)。

## 模型与许可

- Qwen3.5-0.8B GGUF（unsloth 量化）：Apache 2.0
- bge-small-en-v1.5：MIT
- llama.cpp：MIT
