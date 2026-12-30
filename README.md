# 招聘 JD 技能需求分析与个性化查询系统

基于本地小模型（Qwen3.5-0.8B）与向量数据库（Chroma）的招聘 JD 结构化抽取、技能需求分析与个性化技能建议。

- 课程：大数据应用综合实习 II
- 文档：[需求文档](docs/需求文档.md) · [小模型选型调研](docs/小模型选型调研.md)

## 功能

1. **JD 结构化抽取**：用本地 0.8B 模型（llama.cpp，JSON Schema 约束解码、关闭思考）从招聘 JD 中抽取岗位族、技能、学历、经验、薪资、城市
2. **抽取质量评测**：人工 gold 集 + 关键词基线，计算 P/R/F1 与幻觉率，做约束解码/few-shot/技能词表消融
3. **向量数据库**：bge-small embedding + Chroma，做相似 JD 去重与相似岗位检索
4. **业务分析**：技能需求榜、技能组合、薪资分布、城市差异
5. **可视化看板 + 个性化查询**：输入城市/岗位/学历/年限/已有技能，输出需要掌握的技能、薪资参考、差距清单与相似真实 JD，并附一段 0.8B 基于检索 JD 生成的 RAG 建议

## 环境要求

- Windows 11，NVIDIA 显卡（≥ 6GB 显存），驱动支持 CUDA 12.4
- Python 3.12（不依赖 conda 环境）

## 快速开始

```powershell
# 1. 创建并激活虚拟环境
python -m venv .venv
.venv\Scripts\activate

# 2. 安装依赖（torch 用 CPU 版即可：只做 embedding，省掉 2.6GB 的 CUDA 版下载）
pip install torch -i https://mirrors.aliyun.com/pypi/simple/
pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/

# 3. 下载模型（魔搭，国内直连）
python scripts\setup\download_models.py

# 4. 下载 llama.cpp 主程序（GitHub）与 CUDA 运行库（NVIDIA CDN 直连，不走代理）
python scripts\setup\download_runtime.py
python scripts\setup\download_cuda_runtime.py

# 5. 环境验收（GPU/CPU 模式自动检测）
python scripts\setup\verify_setup.py

# 6.（可选）抽取吞吐压测
python scripts\setup\bench_llm.py --n 48 --np 8 --concurrency 8
```

网络不通时可用串行队列：`python scripts\setup\setup_queue.py`（模型 → 主程序 → CUDA DLL → 依赖，支持断点续传）。

## 数据

数据集：LinkedIn Job Postings (2023 - 2024)（Kaggle，作者 arshkon）：https://www.kaggle.com/datasets/arshkon/linkedin-job-postings

下载 zip 放到 `data/raw/`（原始数据不入库），流水线会自动解压。

## 运行

```powershell
# 小样本端到端冒烟（隔离目录 data/processed/smoke500、outputs/smoke500，约 9 分钟）
python scripts\run_pipeline.py --sample 500

# 全量：清洗 → 分层抽样 1 万 → 向量去重 → LLM 抽取 → 分析（抽取 GPU 约 2 小时，可断点续跑）
python scripts\run_pipeline.py --stage clean
python scripts\run_pipeline.py --stage sample
python scripts\run_pipeline.py --stage dedupe
python scripts\run_pipeline.py --stage extract
python scripts\run_pipeline.py --stage analyze

# 评测：生成标注模板 / 导入 gold / 报告 / 消融
python scripts\run_eval.py --make-template
python scripts\run_eval.py --import-annotated outputs\annotation_ai_draft.csv
python scripts\run_eval.py --report
python scripts\run_eval.py --ablations

# 看板 + 个性化查询（含 RAG 建议按钮）
# 方式 A：已激活 .venv 时
streamlit run app\dashboard.py
# 方式 B：不激活虚拟环境，直接用项目内解释器
.venv\Scripts\python.exe -m streamlit run app\dashboard.py
# 浏览器打开 http://localhost:8501（端口被占用可加 --server.port 8502）

# RAG 建议评测（50 个模拟画像 + 有/无上下文消融）
python scripts\run_rag_eval.py
```

**看板说明**：
- 左侧 7 个页面：概览 / 技能需求 / 技能组合 / 薪资 / 城市 / 抽取质量与成本 / 个性化查询；技能需求、技能组合、薪资、城市页左侧有筛选器（岗位族/城市/办公形式/经验档位），图表随筛选联动
- 个性化查询页：选择岗位族（必填）、城市、学历、年限、已有技能 → 点「查询」= 确定性统计输出（Top10 技能、技能组合、薪资中位数/P25/P75、差距清单、Top-5 相似真实 JD，<2 秒）；再点「生成个性化建议（RAG，约 3–5 秒）」= 自动在 8081 端口启动本地 0.8B 模型，基于统计与检索到的 JD 生成一段带 `[J1]` 引用的中文建议（校验失败自动重试/回退模板）
- 看板依赖 `data/processed/jobs_extracted.parquet`（抽取结果）、`data/vectorstore/`（Chroma，用于相似 JD 检索）与 `outputs/tables|figures/`（分析结果）；缺少分析结果时先运行 `python scripts\run_pipeline.py --stage analyze`
- RAG 按钮需要 GPU 空闲（若正在跑全量抽取，请等其结束再点，或页面会回退到模板版本）；关闭看板在终端按 `Ctrl+C`

各阶段也可单独通过 `python -m src.ingest.run_ingest`、`python -m src.embed.run_embed`、`python -m src.extract.run_extract`、`python -m src.analyze.run_analyze` 调用。

> 说明：`data/eval/gold.jsonl`（200 条）为 **AI 辅助初标** 的 gold 集（由大模型按统一规则初标，见 `outputs/annotation_ai_draft.csv` 与 `notes` 列）；报告中已如实说明 AI 使用情况。

## 目录结构

见 [需求文档 - 5.4 目录结构](docs/需求文档.md)。

## 模型与许可

- Qwen3.5-0.8B GGUF（unsloth 量化）：Apache 2.0
- bge-small-en-v1.5：MIT
- llama.cpp：MIT
