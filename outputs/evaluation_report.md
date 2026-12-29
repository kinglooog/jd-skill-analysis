# 抽取质量评测报告

- 生成时间：2026-12-29 23:14:14
- gold 集：200 条；抽取结果：`data\processed\jobs_extracted.parquet`
- gold 中抽取成功：200/200（100.0%）

## 1. 总体指标（LLM vs 基线）

| 方案 | skill_P | skill_R | skill_F1 | hallucination_rate | quote_miss_rate | education_acc | role_family_acc | city_acc | remote_acc | min_experience_years_acc |
|---|---|---|---|---|---|---|---|---|---|---|
| LLM 抽取（默认配置） | 0.807 | 0.776 | 0.791 | 0.000 | 0.200 | 0.927 | 0.325 | 0.937 | 0.848 | 0.876 |
| 关键词+正则基线 | 0.779 | 0.847 | 0.812 | 0.000 | 0.000 | 0.626 | 0.650 | 0.902 | 0.530 | 0.723 |

说明：技能为集合级微平均 P/R/F1；字段准确率在 gold 非空样本上计算；min_experience_years 允许 ±1；
hallucination_rate = 无原文依据技能数 / 抽取技能总数；quote_miss_rate = evidence 引文未能在原文逐字匹配的技能占比。

## 2. 错误分析

- 错误明细已写入 `outputs/eval_errors.csv`（190 条含字段错误或技能差异）
- 最常漏抽的技能 Top 15：Problem Solving(42), Leadership(21), Communication(16), Project Management(6), SQL Server(5), Data Modeling(4), Forecasting(4), MongoDB(4), AWS(4), Data Warehousing(3), scikit-learn(3), Accounting(3), Kubernetes(3), Hadoop(3), Kafka(3)
- 最常多抽的技能 Top 15：Risk Management(30), Healthcare(25), Leadership(17), Software Testing(9), Sales(9), Accounting(8), Finance(7), Product Management(7), Wireframing(7), Marketing(6), Supply Chain(5), Excel(4), Communication(4), Customer Success(3), SQL(2)

样例错误（前 10 条）：

| job_id | 字段错误 | 漏抽技能 | 多抽技能 |
|---|---|---|---|
| 3863616352 | role_family: pred=Data Analytics / BI gold=Product / Project |  | Risk Management |
| 3884438451 |  | Leadership | Risk Management |
| 3884442418 | role_family: pred=Data Analytics / BI gold=Other |  |  |
| 3884444072 |  |  | Leadership |
| 3884806653 | role_family: pred=Data Analytics / BI gold=Other | Project Management;Risk Management | GCP;Healthcare |
| 3884992257 |  |  | Computer Vision;Leadership;Risk Management;Software Testing |
| 3885107883 |  | SQL Server | Finance;Healthcare;SQL |
| 3886213590 | min_experience_years: pred=1 gold=4 |  | Microservices |
| 3886214539 | role_family: pred=Data Analytics / BI gold=Other; remote: pred=hybrid gold=onsite | Problem Solving |  |
| 3887469700 | role_family: pred=Product / Project gold=Other | Communication | Go |

## 3. 消融实验

| 方案 | skill_P | skill_R | skill_F1 | hallucination_rate | quote_miss_rate | education_acc | role_family_acc | city_acc | remote_acc | min_experience_years_acc |
|---|---|---|---|---|---|---|---|---|---|---|
| full（默认：候选技能+约束解码+few-shot+关思考） | 0.810 | 0.783 | 0.796 | 0.000 | 0.226 | 0.935 | 0.325 | 0.937 | 0.848 | 0.883 |
| no_schema（关闭 JSON Schema 约束解码） | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | - | - | - | - | - |
| no_few_shot（去掉 few-shot 示例） | 0.786 | 0.753 | 0.769 | 0.000 | 0.763 | 0.000 | 0.295 | 0.356 | 0.000 | 0.431 |
| thinking（开启思考模式） | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | - | - | - | - | - |
| full_skill_dict（完整技能词典开放列举） | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.984 | 0.404 | 0.943 | 0.839 | 0.886 |
| extractor_full_run（全量抽取结果（默认配置）） | 0.807 | 0.776 | 0.791 | 0.000 | 0.200 | 0.927 | 0.325 | 0.937 | 0.848 | 0.876 |

