# 招聘 JD 技能需求分析与个性化查询系统

> 用**本地 Qwen3.5-0.8B（Q8_0）小模型 + 向量数据库 Chroma**，把约 1 万条英文招聘 JD 抽取成结构化数据，完成技能需求分析、交互式看板与个性化求职建议（含 RAG 建议段）；全流程本地运行、可复现。

- 课程：大数据应用综合实习 II
- 仓库：https://github.com/kinglooog/jd-skill-analysis
- 文档：[需求文档](docs/需求文档.md) · [技术文档](docs/技术文档.md) · [实施方案](docs/实施方案.md) · [小模型选型调研](docs/小模型选型调研.md)
- 数据源：[LinkedIn Job Postings (2023 - 2024)](https://www.kaggle.com/datasets/arshkon/linkedin-job-postings)（Kaggle，作者 arshkon）

## 核心数字一览

| 环节 | 结果 |
|---|---|
| 原始数据 → 清洗 | 123,849 → 110,571 条（去空描述 7、过短 620、乱码 6、完全重复 12,645） |
| 抽样 → 去重 → 抽取 | 不等比例分层抽样 10,000 → 去重后 9,644（356 条重复）→ 抽取 9,651 条（补抽 7 条评测 JD），成功率 100% |
| 抽取耗时 / 显存 | 9,644 条 113.3 分钟（8 路并行，1.42 条/s）；峰值显存 2971 MiB |
| 抽取质量（200 条 gold） | 技能 P 0.807 / R 0.776 / F1 0.791；无依据技能率 0.1%；学历 0.927、城市 0.937、远程 0.848、年限 0.876（基线 0.626 / 0.902 / 0.530 / 0.723） |
| RAG 建议评测（50 画像） | 事实一致率 86.0% vs 无上下文消融 26.0%；回退率 14.0%；平均 2.66 秒/次（归属校验修复后复跑） |
| 分析结果 | 9,651 个岗位、平均 4.33 技能/条、薪资覆盖率 30.8%；产出 10 张表 + 8 张图 |
| Web 前端 | Flask + 原生 HTML/CSS/JS + 本地 Plotly.js，7 个页面 + 个性化查询 + RAG 建议面板（默认端口 8000） |

## 1. 项目简介

招聘 JD 是非结构化文本，直接统计困难。本项目要回答三类问题：

1. **市场要什么**：技能渗透率、技能组合、不同岗位族/城市的差异；
2. **市场给多少**：薪资分布、岗位内技能溢价、门槛（学历/经验/远程）；
3. **个人怎么补**：输入目标岗位/城市/学历/年限/已有技能，输出需要掌握的技能、差距清单、薪资参考与相似真实 JD，并追加一段基于检索结果的本地大模型建议（RAG）。

系统按"数据清洗 → 分层抽样 → 向量去重/建库 → 本地小模型结构化抽取 → 评测与消融 → 统计分析 → Web 看板/个性化查询/RAG 建议"推进；模型文件、运行时与原始数据不入库，仓库提供下载/验收脚本。

## 2. 功能特性

- **数据获取与清洗**：加载 Kaggle LinkedIn JD（兼容 `postings.csv` 与 `job_details/job_postings.csv`），6 步清洗并输出审计表；标题规则映射 8 类岗位族（含排除词，避免行为分析师/景观设计等误判）。
- **不等比例分层抽样**：全行业数据中技术岗仅约 10%，采用 DE、DS/ML 全取，SWE、DA/BI 各 2,000，其余按人口比例分配；每条带 `sample_weight`，市场级统计支持加权还原。
- **本地小模型结构化抽取**：llama.cpp `llama-server`（OpenAI 兼容接口）+ Qwen3.5-0.8B Q8_0；关闭思考、JSON Schema 约束解码、few-shot、**候选技能模式**（关键词候选 cap 30 + 动态 enum）、Pydantic 校验、最多 3 次重试、JSONL 断点续跑；抽取技能/学历/经验/薪资/城市/远程/岗位族与 evidence 引文，并做别名归一与忠实性检查。
- **评测与消融**：200 条分层 gold 集（**AI 辅助初标，如实披露**），技能集合微平均 P/R/F1、字段准确率、幻觉率、引文匹配率；关键词+正则基线；5 组消融（完整配置 / 关闭约束解码 / 无 few-shot / 开启思考 / 完整技能词典开放列举）。
- **向量层**：bge-small-en-v1.5（384 维，CPU）+ Chroma 1.5.9；相似 JD 去重（阈值 0.95 + 标题 Jaccard ≥ 0.5 门控，Union-Find）；个性化页按用户画像检索 Top-5 相似 JD（角色/城市过滤 + 回退填充）。
- **业务分析**：技能需求 Top 30（总体/岗位族，支持加权份额）、技能组合 Pair/Triple（支持度/lift）、薪资分布与同岗位族技能溢价、城市/学历/经验/远程分布；薪资清洗剔除 `<1 万` 或 `>100 万美元/年` 的异常值并保留覆盖率说明。
- **Web 可视化看板（主实现）**：Flask + 原生 HTML/CSS/JS + 本地 Plotly.js（无 CDN 依赖），编辑风格视觉设计；7 个页面：个性化查询（默认首页）、概览、技能需求、技能组合、薪资、城市、评测与成本；筛选条（岗位族/城市/办公形式/经验）联动并带图注与指标说明。
- **个性化查询（确定性 4 类输出）**：岗位族必填，城市/学历/年限/已有技能可选；样本不足 30 时逐级放宽条件并提示；输出技能 Top 10、常见组合、薪资中位数/P25/P75（含覆盖率）、差距清单、相似真实 JD（标题/公司/城市/相似度）。
- **RAG 个性化建议**：把用户画像 + 统计事实 + Top-5 相似 JD（编号 `[J1]`…`[J5]`）压成上下文，由独立端口的 0.8B 模型生成 3–5 句中文建议（先补什么/怎么补/薪资预期）；要求只基于上下文、引用可追溯，校验失败重试 1 次，仍失败回退模板；**用户技能归属校验**防止把市场高频/缺口技能误说成用户已具备。
- **旧版 Streamlit 看板**：`app/dashboard.py` 保留可用（端口 8501），作为备选/对照。

## 3. 系统架构与数据流

```text
Kaggle LinkedIn JD (123,849)
   │ 清洗/去重/标题规范化/岗位族映射（审计表）
   ▼
清洗后 110,571 ──► 不等比例分层抽样 10,000（带 sample_weight）
   │
   ├──► bge-small-en-v1.5 编码 ──► Chroma(jd_postings)
   │                                ├─ 相似去重（0.95 + 标题门控）→ 9,644 代表记录
   │                                └─ 相似岗位检索（个性化页/RAG 上下文 Top-5）
   ▼
本地 llama-server + Qwen3.5-0.8B Q8_0（8 路并行、约束解码、关思考、few-shot、候选技能）
   │ 抽取 9,644 + 补抽 7 条 = 9,651 条结构化 JD（Parquet）
   ├──► 评测层：200 条 gold（AI 辅助初标）→ P/R/F1、基线、幻觉率、5 组消融
   ├──► 分析层：技能/组合/薪资/城市 → outputs/tables/*.csv + outputs/figures/*
   └──► 应用层：Flask Web 前端（7 页）──► 个性化查询（app/personalize.py）
                                            └─► RAG 建议（src/rag/，独立 8081 端口）
```

关键中间产物（均不提交 Git）：

- `data/processed/jobs_clean.parquet`、`jobs_sample.parquet`、`dedupe.parquet`、`jobs_to_extract.parquet`
- `data/processed/extract_results.jsonl`（按 job_id 缓存，可续跑）、`jobs_extracted.parquet`（抽取宽表）
- `data/vectorstore/`（Chroma 持久化）、`models/`、`runtime/llama.cpp/`

## 4. 数据说明

### 4.1 数据源

- 数据集：**LinkedIn Job Postings (2023 - 2024)**（Kaggle，`arshkon`）
- 链接：https://www.kaggle.com/datasets/arshkon/linkedin-job-postings
- 规模：123,849 条职位；英文，美国岗位为主；字段包括 `job_id`、`title`、`description`、`location`、`salary_min/max`、`work_type`、`formatted_work_type` 等
- 使用方式：从 Kaggle 手动下载 zip 放入 `data/raw/`（原始文件不入库），流水线自动解压加载；仅使用公开数据，不额外爬取
- 数据限制：全英文/美国市场；无学校要求字段；薪资覆盖率约 30.8%，薪资结论仅代表有薪资样本

### 4.2 清洗与抽样

清洗审计（`outputs/cleaning_audit.csv`）：

| 步骤 | 输入 | 删除 | 删除比例 |
|---|---:|---:|---:|
| 空描述 | 123,849 | 7 | 0.01% |
| 描述过短（<200 字符） | 123,842 | 620 | 0.50% |
| 乱码/异常编码 | 123,222 | 6 | 0.00% |
| 完全重复 | 123,216 | 12,645 | 10.26% |
| 文本/标题规范化 | 110,571 | 0 | — |

抽样（`outputs/sampling_summary.csv`，`seed=42`）：

| 岗位族 | 总体 | 抽样 | 权重 |
|---|---:|---:|---:|
| Other | 75,817 | 3,685 | 20.57 |
| Marketing / Sales / Finance | 16,851 | 819 | 20.58 |
| Software Engineering | 8,638 | 2,000 | 4.32 |
| Data Analytics / BI | 3,668 | 2,000 | 1.83 |
| Product / Project | 3,349 | 163 | 20.55 |
| Design | 962 | 47 | 20.47 |
| Data Engineering | 650 | 650 | 1.00 |
| Data Science / ML | 636 | 636 | 1.00 |

去重（`outputs/dedupe_audit.csv`）：10,000 条中 531 对候选合并为 **356 条重复**（最大簇 10 条），保留 9,644 条代表记录；为覆盖评测集另补抽 7 条被去重掉的 JD，最终抽取宽表 **9,651 条**。

## 5. 关键结果

### 5.1 抽取质量（`outputs/evaluation_report.md`，200 条 gold）

| 方案 | skill P | skill R | skill F1 | 幻觉率 | 学历 | 岗位族 | 城市 | 远程 | 年限 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| LLM 抽取（默认配置） | 0.807 | 0.776 | **0.791** | 0.000 | **0.927** | 0.325 | **0.937** | **0.848** | **0.876** |
| 关键词+正则基线 | 0.779 | **0.847** | **0.812** | 0.000 | 0.626 | **0.650** | 0.902 | 0.530 | 0.723 |

- 技能 F1 略低于关键词基线（基线召回更高），但 LLM 在学历/远程/年限等语义字段上显著更好，且技能带原文 evidence 引文（引文逐字匹配率 80.0%）；岗位族准确率低（0.325），因此分析层使用**规则映射的岗位族**（200 条 gold 上规则映射约 0.650，`analysis_summary.md` 中岗位族分布按规则映射统计）。
- 错误主要来自软技能漏抽（Problem Solving、Leadership、Communication）与跨岗位泛化技能多抽（Risk Management、Healthcare 等），详见报告错误分析。

### 5.2 消融实验（`outputs/ablation_results.json`，200 条 gold）

| 方案 | 成功条数 | skill F1 | 关键观察 |
|---|---:|---:|---|
| full（候选技能 + 约束解码 + few-shot + 关思考） | 200/200 | 0.796 | 作为完整对照（与全量结果 0.791 接近） |
| no_schema（关闭 JSON Schema 约束解码） | 0/200 | 0.000 | 输出无法稳定解析为合法 JSON |
| no_few_shot（去掉 few-shot） | 200/200 | 0.769 | 字段准确率骤降：学历/远程 0，城市 0.356，年限 0.431 |
| thinking（开启思考模式） | 0/200 | 0.000 | 0.8B 把 token 预算耗在思考内容上，结构化输出失败 |
| full_skill_dict（154 技能全词表开放列举） | 104/200 | 0.000 | 模型倾向抄词表/枚举，且输出截断，技能抽取不可用 |
| extractor_full_run（全量 9,651 条结果） | — | 0.791 | 与 200 条重跑的 full 基本一致 |

结论：在 0.8B 模型上，**约束解码 + 候选技能模式 + 关闭思考**是让结构化输出可用的必要条件；few-shot 对字段准确率尤其关键；全词表枚举反而不可用。这也解释了为什么没有采用"直接把 154 个技能 enum 塞进 prompt"的朴素方案。

### 5.3 RAG 建议评测（`outputs/rag_eval_report.md`，50 个模拟画像）

| 指标 | RAG（有检索上下文） | 无上下文直接建议（消融） |
|---|---:|---:|
| 事实一致率（技能/薪资均在上下文内） | **86.0%** | 26.0% |
| 引用有效率（`[Jk]` 均在 Top-5 相似 JD 内） | **86.0%** | — |
| 回退率（校验失败改用模板） | 14.0%（7/50） | — |
| 平均生成耗时（GPU，单槽位 8081 端口） | **2.66 秒** | — |
| 事实类错误总数 | 12 | 78 |

> 上表为增加"用户技能归属校验"后复跑 50 个模拟画像的结果（2026-12-30）；修复前同画像集为事实一致率 78.0%、回退率 22.0%、平均 2.59 秒。

校验规则（`src/rag/validate.py`）：① 引用的 JD 编号必须存在于本次检索的 Top-5；② 建议中出现的技能词必须属于「高频技能 ∪ 缺口 ∪ 已有技能」；③ 薪资数字必须与上下文统计值一致（2% 误差内）；④ **用户技能归属**——出现"您已具备/掌握/已有…"等表述时，该句提到的技能必须全是用户画像中选择的已有技能（修复模型把市场高频/缺口技能误归给用户的问题）；失败重试 1 次，仍失败回退模板。

### 5.4 业务分析摘要（`outputs/tables/analysis_summary.md`）

- **岗位族分布（规则映射）**：Other 37.0%、SWE 20.2%、DA/BI 20.1%、Marketing/Sales/Finance 8.3%、DE 6.4%、DS/ML 5.9%、Product/Project 1.7%、Design 0.5%
- **技能需求 Top 10（抽样权重还原，全行业口径）**：Communication 44.1%、Healthcare 35.0%、Risk Management 23.9%、Leadership 23.9%、Sales 21.9%、Excel 13.2%、Problem Solving 12.2%、Marketing 11.0%、Project Management 8.9%、Accounting 8.7%；技术技能在未加权口径下更突出（SQL 13.3%、Python 13.4%），看板同时提供加权/未加权解释。
- **技能组合（按 lift）**：Python+SQL（support 1.3%，lift 10.79）、Finance+Forecasting（lift 6.24）、Marketing+Social Media（lift 6.01）、Accounting+Finance（support 3.7%，lift 5.96）等
- **薪资中位数（有薪资样本）**：Other $70,000（1,037 条）、DA/BI $97,500（616）、SWE $127,500（575）、Marketing/Sales/Finance $82,500（268）、DS/ML $170,000（210）、DE $140,400（184）、Product/Project $125,000（62）、Design $82,500（17）
- **技能薪资溢价（同岗位族内，两组各 ≥30）**：Other 族 Finance +65.6%、Project Management +55.3%；MSF 族 Finance +53.9%、Risk Management +43.1%；SWE 族 Go +32.0%；DA/BI 族 Oracle +25.9% 等
- **城市岗位数 Top 5**：New York 336、Chicago 161、Austin 157、Dallas 143、Atlanta 139；Seattle 中位薪资最高（$141,538，50 条有薪资）
- 输出文件：`outputs/tables/*.csv`（10 个）+ `outputs/figures/fig_*.png|html`（8 个）

## 6. 环境要求与安装

### 6.1 要求

- 操作系统：Windows 11（项目不使用虚拟机/Docker/WSL/Java）
- Python 3.12（项目内 `.venv`，不创建 conda 环境）
- GPU：NVIDIA 显卡 ≥ 6GB 显存 + 驱动支持 CUDA 12.4（本机 RTX 4050 Laptop 6GB）；无 GPU 时可退回 CPU 模式，但抽取会非常慢
- 磁盘：模型 + 运行时 + 数据约需 8–10GB 空闲空间
- 网络：模型从魔搭下载、llama.cpp 从 GitHub 下载、CUDA DLL 从 NVIDIA CDN 下载；GitHub 访问不通时可使用代理（本机使用 Clash 7897）

### 6.2 安装步骤（PowerShell）

```powershell
# 1. 克隆仓库并进入目录
git clone https://github.com/kinglooog/jd-skill-analysis.git
cd jd-skill-analysis

# 2. 创建虚拟环境
python -m venv .venv
# 若激活脚本被执行策略拦截，可直接使用 .venv\Scripts\python.exe 执行下面所有命令；
# 或仅对当前窗口放开：Set-ExecutionPolicy -Scope Process Bypass; .venv\Scripts\Activate.ps1

# 3. 安装依赖（torch 装 CPU 版即可：仅用于 embedding，省掉 2.6GB CUDA 版下载）
.venv\Scripts\python.exe -m pip install torch -i https://mirrors.aliyun.com/pypi/simple/
.venv\Scripts\python.exe -m pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/

# 4. 下载模型（魔搭；Qwen3.5-0.8B-Q8_0.gguf 约 774MB + bge-small-en-v1.5）
.venv\Scripts\python.exe scripts\setup\download_models.py

# 5. 下载 llama.cpp b13733（Windows CUDA 12.4 预编译）与 CUDA 运行库 DLL（cublas/cublasLt/cudart）
.venv\Scripts\python.exe scripts\setup\download_runtime.py
.venv\Scripts\python.exe scripts\setup\download_cuda_runtime.py

# 6. 环境验收（自动检测 GPU/CPU 模式）
.venv\Scripts\python.exe scripts\setup\verify_setup.py

# 7.（可选）抽取吞吐压测
.venv\Scripts\python.exe scripts\setup\bench_llm.py --n 48 --np 8 --concurrency 8
```

- 网络不稳定时可使用串行队列（模型 → 主程序 → CUDA DLL → 依赖，支持断点续传与完整性校验）：`.venv\Scripts\python.exe scripts\setup\setup_queue.py`
- 运行时代码版本：llama.cpp **b13733**；模型 `models/Qwen3.5-0.8B-GGUF/Qwen3.5-0.8B-Q8_0.gguf`（774MB）；embedding `models/bge-small-en-v1.5/`
- `models/`、`runtime/`、`data/raw|processed|vectorstore/`、`logs/` 均被 `.gitignore` 忽略，需要按上述脚本/步骤重新下载

### 6.3 获取数据

1. 打开 https://www.kaggle.com/datasets/arshkon/linkedin-job-postings 下载 zip；
2. 将 zip 放到 `data/raw/`（文件名不限，`load_postings` 兼容根目录 `postings.csv` 或 `job_details/job_postings.csv`）；
3. 后续 `run_pipeline.py --stage clean` 会自动解压、清洗并输出审计表。

## 7. 运行流水线

### 7.1 小样本冒烟（推荐先跑）

```powershell
.venv\Scripts\python.exe scripts\run_pipeline.py --sample 500
```

- 使用隔离目录 `data/processed/smoke500/`、`data/vectorstore_smoke500/`、`outputs/smoke500/`，不会覆盖全量结果
- 500 条约 9 分钟（清洗 40 秒、编码 45 秒、去重、抽取 495 条约 6.6 分钟），用于验证环境、GPU 与流水线

### 7.2 全量运行

```powershell
# 清洗 → 抽样 10,000 → 去重（bge + Chroma）→ LLM 抽取 → 分析
.venv\Scripts\python.exe scripts\run_pipeline.py --stage clean
.venv\Scripts\python.exe scripts\run_pipeline.py --stage sample
.venv\Scripts\python.exe scripts\run_pipeline.py --stage dedupe
.venv\Scripts\python.exe scripts\run_pipeline.py --stage extract
.venv\Scripts\python.exe scripts\run_pipeline.py --stage analyze

# 也支持一条命令从当前阶段继续（已有缓存/结果会跳过）
.venv\Scripts\python.exe scripts\run_pipeline.py
```

| 阶段 | 说明 | 输出 |
|---|---|---|
| `clean` | 加载 Kaggle zip/csv、6 步清洗、标题归一与岗位族映射 | `data/processed/jobs_clean.parquet`、`outputs/cleaning_audit.csv` |
| `sample` | 不等比例分层抽 10,000 条（seed 42）+ 按比例抽 200 条评测集 | `jobs_sample.parquet`、`outputs/sampling_summary.csv`、`data/eval/jobs_eval.parquet` |
| `dedupe` | bge 编码 + Chroma 建库 + 余弦相似度去重（0.95 + 标题门控） | `data/vectorstore/`、`dedupe.parquet`、`jobs_to_extract.parquet`、`outputs/dedupe_audit.csv` |
| `extract` | 启动 llama-server（8 槽位），并发调用 0.8B 模型；JSONL 缓存续跑 | `data/processed/jobs_extracted.parquet`、`extract_results.jsonl`、`outputs/extraction_cost.csv` |
| `analyze` | 技能/组合/薪资/城市统计与图表 | `outputs/tables/*.csv`、`outputs/figures/*`、`outputs/tables/analysis_summary.md` |

- 抽取约 2 小时（RTX 4050 Laptop 6GB 实测 113.3 分钟）；中断后重新执行会按 `job_id` 从 `extract_results.jsonl` 续跑，不重复调用已完成条目。
- 可单独调用各模块：`python -m src.ingest.run_ingest`、`python -m src.embed.run_embed`、`python -m src.extract.run_extract`、`python -m src.analyze.run_analyze`。

### 7.3 评测与消融

```powershell
# 生成标注模板（200 条 JD 的技能/字段空列，便于人工复核/标注）
.venv\Scripts\python.exe scripts\run_eval.py --make-template
# 导入当前使用的 gold（本项目为 AI 辅助初标产物）
.venv\Scripts\python.exe scripts\run_eval.py --import-annotated outputs\annotation_ai_draft.csv
# 生成评测报告（P/R/F1、基线、幻觉率、错误分析）
.venv\Scripts\python.exe scripts\run_eval.py --report
# 5 组消融（需 GPU，约 30 分钟；可用 --conditions 指定子集）
.venv\Scripts\python.exe scripts\run_eval.py --ablations
```

### 7.4 RAG 建议评测

```powershell
.venv\Scripts\python.exe scripts\run_rag_eval.py
# 可选：--limit 10 小规模试跑；--skip-naive 跳过无上下文消融
```

- 默认 50 个模拟画像（岗位族 × 城市 × 学历 × 年限 × 已有技能），每个画像先跑确定性查询，再分别调用 RAG 建议与无上下文基线
- 输出：`outputs/rag_eval_report.md`、`outputs/rag_eval_summary.json`、`outputs/rag_eval_details.jsonl`
- 需先启动好抽取宽表与向量库；脚本会自行启动 8081 端口的 llama-server（GPU 模式），结束后关闭

## 8. Web 应用与 API

### 8.1 启动

```powershell
# 主前端：Flask + 原生 HTML/CSS/JS + 本地 Plotly.js
.venv\Scripts\python.exe webapp\server.py
# 浏览器打开 http://localhost:8000

# 备选：旧版 Streamlit 看板
.venv\Scripts\python.exe -m streamlit run app\dashboard.py
# 浏览器打开 http://localhost:8501
```

- 启动时加载 `config/config.yaml`，预热 embedding 模型与 Chroma；依赖 `data/processed/jobs_extracted.parquet` 与 `data/vectorstore/`
- 关闭服务在终端按 `Ctrl+C`；RAG 建议需要本地 llama-server（独立 8081 端口）且 GPU 空闲；GPU 不可用或校验失败时页面显示模板回退版本
- 前端默认连接同源 `/api/*`；页面与 Plotly.js 均本地提供，无需外网/CDN

### 8.2 页面

| 页面（路由） | 内容 |
|---|---|
| 个性化查询 `#/personalize`（首页） | 表单：岗位族（必填）、城市、学历、工作年限、已有技能（可搜索多选，展示全部候选技能）；输出数据带 4 指标、技能需求 Top10 条形图、差距清单、薪资中位数与 P25–P75 区间、常见技能组合、相似真实 JD Top-5；底部深色「本地模型建议」面板点击「生成建议」得到 RAG 建议 |
| 概览 `#/overview` | 流水线漏斗（123,849 → 110,571 → 10,000 → 9,644 → 9,651）、岗位族分布、核心指标 |
| 技能需求 `#/skills` | Top 20 技能渐变条形图、技能 × 岗位族热力图（技能为行、岗位族为列 + automargin）、明细表 |
| 技能组合 `#/cooccur` | 共现气泡图、Pair/Triple 支持度与 lift 表 |
| 薪资 `#/salary` | 薪资指标带、岗位族箱线图、城市/经验横条图、技能溢价表、覆盖率提示 |
| 城市 `#/city` | Top 20 城市岗位数、城市详情（岗位数/薪资/技能 Top） |
| 评测与成本 `#/quality` | 评测评分卡、LLM vs 基线分组柱、消融柱与明细表、错误分析、耗时直方图、报告原文渲染 |

所有看板页面顶部共享筛选条（岗位族 / 城市 / 办公形式 / 经验要求）与重置按钮，筛选条件通过 `/api/dashboard` 联动；每个页面附阅读说明与图注。

### 8.3 个性化查询与 RAG 规则

1. **确定性部分**（不调用 LLM，<2 秒）：按岗位族/城市/学历/年限过滤；样本 <30 时依次放宽城市→学历→年限并提示；计算技能 Top10、组合、薪资分布、差距清单；用 Chroma 检索 Top-5 相似 JD（未过滤结果不足时补足）。
2. **RAG 建议**（独立按钮触发，`POST /api/advice`）：上下文包含用户画像（含"仅掌握这些技能"归属提示）、市场统计、缺口、薪资与 Top-5 相似 JD `[J1]…[J5]`；0.8B 生成 JSON `{advice, focus_skills, cited}`；校验引用/技能范围/薪资数字/**用户技能归属**；失败重试 1 次，仍失败回退模板；页面标注"基于 N 条相似 JD 由本地 0.8B 模型生成，仅供参考"。

### 8.4 API 一览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/meta` | 岗位族列表、Top 30 城市、154 个技能及类别、数据集摘要 |
| POST | `/api/query` | 请求体：`{role_family, city?, education?, years?, user_skills?}`；返回确定性个性化查询结果（统计、差距、相似 JD 等） |
| POST | `/api/advice` | 同上请求体；重新计算并调用本地 0.8B 生成建议，返回 `advice / focus_skills / cited / errors / latency / source / n_similar / cited_items` |
| GET | `/api/dashboard?page=overview\|skills\|cooccur\|salary\|city\|quality` | 看板各页数据；可带 `role_family / city / remote / experience` 筛选参数 |

示例：

```powershell
# PowerShell 调用个性化查询
$body = @{ role_family = "Data Analytics / BI"; city = "New York"; education = "bachelor"; years = 1; user_skills = @("Python", "SQL", "Excel") } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/query -ContentType "application/json" -Body $body
```

## 9. 目录结构

```text
bigdatawork2/
├── README.md
├── requirements.txt
├── config/config.yaml               # 路径、模型、并发、抽样、阈值
├── data/                            # 原始/处理/向量库/评测数据（大文件不入库）
├── models/                          # GGUF 与 bge-small（不入库）
├── runtime/llama.cpp/               # llama-server.exe + CUDA DLL（不入库）
├── logs/                            # 运行日志（不入库）
├── src/
│   ├── common.py                    # 配置加载、路径、日志、随机种子
│   ├── ingest/                      # download_data · clean · role_map · sample · run_ingest
│   ├── extract/                     # skills_dict · schema · prompts · client · server · run_extract · postprocess · synthetic
│   ├── embed/                       # encoder · store · dedupe · retrieval · run_embed
│   ├── evaluate/                    # gold · metrics · baseline · ablation
│   ├── analyze/                     # skills · cooccur · salary · geo · figures · run_analyze
│   └── rag/                         # context · prompts · validate · generate
├── app/
│   ├── personalize.py               # 个性化查询确定性计算
│   └── dashboard.py                 # 旧版 Streamlit 入口（备选）
├── webapp/
│   ├── server.py                    # Flask API + 页面服务（端口 8000）
│   ├── templates/index.html         # 单页应用骨架
│   └── static/                      # styles.css · app.js · plotly.min.js
├── scripts/
│   ├── setup/                       # download_models/runtime/cuda_runtime · verify_setup · bench_llm · setup_queue
│   ├── run_pipeline.py              # 一键流水线（--sample N 隔离冒烟）
│   ├── run_eval.py                  # gold 评测/基线/消融
│   ├── run_rag_eval.py              # RAG 建议评测
│   └── dev/                         # 开发期辅助脚本
├── outputs/
│   ├── annotation_template.csv      # 标注模板（200 条）
│   ├── annotation_ai_draft.csv      # AI 辅助初标产物（含 notes）
│   ├── evaluation_report.md         # 抽取评测报告
│   ├── ablation_results.json        # 消融结果
│   ├── rag_eval_report.md/.json/.jsonl
│   ├── extraction_cost.csv
│   ├── cleaning_audit.csv / sampling_summary.csv / dedupe_audit.csv
│   ├── tables/                      # 10 张分析 CSV + analysis_summary.md
│   └── figures/                     # 8 张图（PNG/HTML）
├── data/eval/gold.jsonl             # 200 条 gold（AI 辅助初标，入库）
└── docs/                            # 需求/技术/实施方案/小模型选型调研
```

## 10. 复现说明与已知限制

### 复现保障

- 随机种子固定（抽样/评测 `seed=42`）；LLM `temperature=0`；抽取结果按 `job_id` 缓存，重跑不重复调用
- 直接依赖版本在 `requirements.txt` 中固定（安装时另需 CPU 版 torch，见 6.2）；`config/config.yaml` 管理模型路径、并发、抽样数与阈值
- 小样本模式 `--sample 500` 使用独立目录，不覆盖全量结果；全量流水线各阶段可独立重跑
- 关键产物均已提交到仓库（gold、评测报告、消融结果、分析表/图、RAG 评测结果）；模型、运行时、原始数据与向量库通过脚本/说明复现

### 已知限制

1. **数据范围**：仅英文、美国为主的 LinkedIn 2023–2024 职位，结论不能直接外推到中文市场或其它年份；如需更换中文数据源，需重跑清洗与抽样（schema/流水线复用）。
2. **gold 集为 AI 辅助初标**：200 条评测集由 AI 按统一规则初标并保留 `notes` 不确定项，不是人工逐条标注；技能 F1 0.791 应理解为"与 AI 初标口径的一致性"，报告已如实说明 AI 参与方式和局限。
3. **岗位族字段**：LLM 直接预测岗位族准确率仅 0.325，分析层改用标题规则映射；规则映射在 gold 上约 0.650，仍是近似口径。
4. **薪资覆盖**：约 30.8% 的 JD 有可解析薪资，薪资分布与溢价仅代表有薪资样本；已剔除 <1 万 / >100 万美元/年的异常值，报告中所有薪资结论均标注覆盖率。
5. **技能词典封闭**：抽取技能限定在 154 个规范技能（+ 别名），词典外技能只写入 `other_skills`，会漏掉长尾技能。
6. **0.8B 模型能力边界**：关闭约束解码、开启思考或使用全词表枚举时，200 条消融中成功率为 0%–52%；RAG 建议仍有 14% 因校验失败回退模板；0.8B 生成文本仅作表达层，不参与统计事实计算。
7. **单机单用户**：Web 前端面向本地演示；未做登录、并发限流、HTTPS 等生产能力。

## 11. AI 辅助使用说明（诚实披露）

按课程要求，项目中的 AI 参与情况如实说明如下：

- **代码与文档开发**：使用 AI 编程助手（ZCode）辅助编写/调试流水线代码、评测脚本、前端与文档草稿；所有命令在本机执行，结果由本人检查并按检查点确认后提交。需求取舍、数据源选择、模型拍板、界面迭代方向由本人决定。
- **gold 评测集**：`data/eval/gold.jsonl`（200 条）是 **AI 辅助初标**（4 个子代理按统一规则逐条标注，生成 `outputs/annotation_ai_draft.csv` 并保留不确定项的 `notes` 列），**不是**人工逐条标注；项目与报告中均按此口径披露，不将 AI 标注声称为人工标注。
- **RAG 建议文本**：由本地部署的 Qwen3.5-0.8B 模型生成，属于系统输出而非人工撰写；其事实来源限定为程序计算的统计结果与检索到的相似 JD，并经规则校验/模板回退。
- **报告撰写**：报告将在相应章节按课程模板进一步列明使用的 AI 工具、辅助环节、具体用途与占比，并确保核心方法与结果可在本仓库中复现、可验证。

## 12. 模型、工具与许可

- Qwen3.5-0.8B Q8_0 GGUF（unsloth 量化，魔搭 `unsloth/Qwen3.5-0.8B-GGUF`）：Apache 2.0
- bge-small-en-v1.5（BAAI）：MIT
- llama.cpp（b13733）：MIT
- Kaggle LinkedIn Job Postings (2023 - 2024)：仅用于课程学习与研究，遵循 Kaggle 数据集条款；原始数据不随仓库分发

## 13. 相关文档

- [需求文档](docs/需求文档.md)：业务需求、数据/功能需求、技术方案（v0.5）
- [技术文档](docs/技术文档.md)：实现细节、评测方法、RAG 设计、性能实测（v1.3）
- [实施方案](docs/实施方案.md)：里程碑与完成状态
- [小模型选型调研](docs/小模型选型调研.md)：候选模型对比与选型依据
