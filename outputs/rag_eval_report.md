# RAG 个性化建议评测报告

- 生成时间：2026-12-30 19:36:58
- 模拟画像数：50
- 模型：Qwen3.5-0.8B Q8_0（本地 GPU，独立 8081 端口）

## 1. 总体指标

| 指标 | RAG（有检索上下文） | 无上下文直接建议（消融） |
|---|---|---|
| 事实一致率（技能/薪资均在上下文内） | 86.0% | 26.0% |
| 引用有效率（引用的 [Jk] 均真实存在） | 86.0% | - |
| 回退率（校验失败改用模板） | 14.0% | - |
| 平均生成耗时 | 2.66 s | - |

说明：事实一致率 = 建议文本中提到的技能词都属于上下文允许集合（高频技能 ∪ 缺口 ∪ 已有技能）、且薪资数字与统计参考一致；引用有效率 = 模型成功产出通过校验的 RAG 建议（引用编号在 Top-5 相似岗位内）。

## 2. 样例（前 3 个画像）

- 画像：Data Analytics / BI｜城市=Atlanta｜学历=bachelor｜年限=1｜已有技能=Excel, Data Modeling, Problem Solving（匹配 742 条）
  - RAG 建议（rag，4.61s）：根据用户仅有 Excel、Data Modeling 和 Problem Solving 的技能，且薪资参考中位数仅为 $85,000，建议优先补强 Communication 和 Risk Management 技能，以提升岗位匹配度。学习路径可结合用户已有的 Problem Solving 能力，通过数据建模实践来掌握数据可视化与风险分析。薪资预期参考中位数 $85,000，P25 为 $69,495，P75 为 $117,834。
  - 无上下文建议：鉴于你仅有1年经验且仅有Excel基础，建议优先补齐Data Modeling和SQL技能，这是数据分析师的核心门槛。在Atlanta，薪资预期约为$70k-$90k，但需警惕市场波动，建议通过LinkedIn和行业会议（如BI协会）建立人脉。
- 画像：Marketing / Sales / Finance｜城市=New York｜学历=bachelor｜年限=1｜已有技能=Oracle, Docker, Healthcare（匹配 397 条）
  - RAG 建议（rag，1.55s）：鉴于您已掌握 Oracle、Docker 和 Healthcare 等基础技能，建议优先补强 Sales 和 Communication 技能，以匹配 Market 统计中的高频需求。[J1] 中的 Business Development Executive 岗位展示了 Sales 与 Finance 的结合，可参考其薪资水平（$60,508）作为参考。[J2] 的 Account Executive 则侧重于 Communication 与 Sales 的交叉，适合您现有的 Healthcare 背景。建议通过实际项目或实习实践来弥补市场高频技能，并关注薪资范围（$46,540-$88,935）。
  - 无上下文建议：鉴于你拥有 Oracle 和 Docker 等成熟技术栈，且身处纽约，建议优先补齐 **AWS 基础架构** 或 **Python 数据分析** 技能，以匹配 Marketing 或 Finance 岗位对数据驱动决策的需求。薪资预期可参考 **$120k - $150k**，但需警惕薪资涨幅过快，建议通过 LinkedIn 和 GitHub 积累项目经验。
- 画像：Marketing / Sales / Finance｜城市=Boston｜学历=None｜年限=1｜已有技能=GCP, Supply Chain, Communication, Project Management（匹配 397 条）
  - RAG 建议（rag，1.49s）：基于您的背景，您最优先补的 Gap Skill 是 Sales（68.0% 缺口），其次是 Marketing（32.2%）和 Finance（12.6%）。建议优先学习 Salesforce 或 HubSpot 等工具以增强销售能力，同时利用 Excel 和 Communication 技能在销售流程中应用。薪资预期参考中位数 $60,508，但 P25 薪资仅为 $46,540，建议提前规划。
  - 无上下文建议：鉴于您仅有1年经验且已掌握GCP、供应链、沟通及项目管理等基础技能，建议优先补齐**数据分析与业务洞察**能力，这是连接技术与业务的桥梁。在波士顿地区，该岗位对数据敏感度要求较高，可考虑学习SQL或Python基础，以快速提升从数据到决策的转化效率。薪资预期方面，由于您处于起步阶段，建议目标薪资为市场平均值的60%-70%，但需警惕初期薪资涨幅缓慢，建议通过实习或短期项目积累实战经验后再申请正式工作。

## 3. 失败/回退案例

- Marketing / Sales / Finance / Boston：salary number not in context: 80,000; salary number not in context: 100,000
- Data Engineering / Boston：salary number not in context: 130,000; salary number not in context: 160,000
- Data Analytics / BI / None：salary number not in context: 100,000; salary number not in context: 130,000
- Marketing / Sales / Finance / Phoenix：claims user already has skills not in profile: ['Marketing', 'Sales']
- Software Engineering / Austin：skills in advice outside context: ['REST API']
- Software Engineering / Boston：salary number not in context: 100,000; salary number not in context: 130,000
- Data Analytics / BI / Houston：salary number not in context: 90,000; salary number not in context: 100,000
