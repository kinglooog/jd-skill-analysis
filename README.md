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

# 前端（主推）：定制界面（Flask + 原生 HTML/CSS/JS，编辑风格）
.venv\Scripts\python.exe webapp\server.py
# 浏览器打开 http://localhost:8000

# 旧版 Streamlit 看板（保留可用）
.venv\Scripts\python.exe -m streamlit run app\dashboard.py
# 浏览器打开 http://localhost:8501

# RAG 建议评测（50 个模拟画像 + 有/无上下文消融）
python scripts\run_rag_eval.py
```

**前端说明（webapp，主推）**：
- 顶部导航 7 个页面：**个性化查询**（默认首页）/ 概览 / 技能需求 / 技能组合 / 薪资 / 城市 / 评测与成本
- 个性化查询：填写岗位族（必填）、城市、学历、工作年限、已有技能（可搜索多选）→ 点「生成我的求职简报」得到数据带 4 指标 + 技能需求 Top10 条形图 + 差距清单 + 薪资中位数/P25–P75 区间 + 常见技能组合 + 相似真实 JD（向量检索 Top-5）；页面底部深色「本地模型建议」面板点击「生成建议」由本地 0.8B 基于统计与相似 JD 生成带 `[J1]` 引用的中文建议（校验失败自动回退模板）
- 数据看板页顶部有筛选条（岗位族 / 城市 / 办公形式 / 经验要求）+ 重置按钮，图表随筛选联动；每页有阅读说明与图注
- 后端 API：`GET /api/meta`、`POST /api/query`、`POST /api/advice`、`GET /api/dashboard?page=...`；依赖 `data/processed/jobs_extracted.parquet` 与 `data/vectorstore/`（Chroma）
- RAG 生成需要 GPU 空闲（若正在跑全量抽取，请等其结束再点，或页面会回退到模板版本）；关闭服务在终端按 `Ctrl+C`

各阶段也可单独通过 `python -m src.ingest.run_ingest`、`python -m src.embed.run_embed`、`python -m src.extract.run_extract`、`python -m src.analyze.run_analyze` 调用。

> 说明：`data/eval/gold.jsonl`（200 条）为 **AI 辅助初标** 的 gold 集（由大模型按统一规则初标，见 `outputs/annotation_ai_draft.csv` 与 `notes` 列）；报告中已如实说明 AI 使用情况。

## 目录结构

见 [需求文档 - 5.4 目录结构](docs/需求文档.md)。

## 模型与许可

- Qwen3.5-0.8B GGUF（unsloth 量化）：Apache 2.0
- bge-small-en-v1.5：MIT
- llama.cpp：MIT
