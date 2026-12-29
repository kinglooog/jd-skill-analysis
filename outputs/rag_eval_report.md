# RAG 个性化建议评测报告

- 生成时间：2026-12-29 23:20:47
- 模拟画像数：50
- 模型：Qwen3.5-0.8B Q8_0（本地 GPU，独立 8081 端口）

## 1. 总体指标

| 指标 | RAG（有检索上下文） | 无上下文直接建议（消融） |
|---|---|---|
| 事实一致率（技能/薪资均在上下文内） | 78.0% | 26.0% |
| 引用有效率（引用的 [Jk] 均真实存在） | 78.0% | - |
| 回退率（校验失败改用模板） | 22.0% | - |
| 平均生成耗时 | 2.59 s | - |

说明：事实一致率 = 建议文本中提到的技能词都属于上下文允许集合（高频技能 ∪ 缺口 ∪ 已有技能）、且薪资数字与统计参考一致；引用有效率 = 模型成功产出通过校验的 RAG 建议（引用编号在 Top-5 相似岗位内）。

## 2. 样例（前 3 个画像）

- 画像：Data Analytics / BI｜城市=Atlanta｜学历=bachelor｜年限=1｜已有技能=Excel, Data Modeling, Problem Solving（匹配 742 条）
  - RAG 建议（rag，3.42s）：鉴于您拥有 Excel 和 Problem Solving 基础，建议优先补齐 Communication 和 Leadership 技能，这两项在高频岗位中占比最高，且能显著提升您在 Atlanta 市场的数据分析竞争力。学习方向上，可结合您已有的 Problem Solving 能力，向 Data Visualization 或 Risk Management 方向深化，以匹配市场统计中 43.8% 和 24.8% 的高频技能缺口。薪资预期方面，参考中位数 $85,000，您目前的薪资水平（P25 $67,600）处于中位数以下，建议通过补充相关技能或参与更多项目来争取提升至 P75 区间 $117,634 的薪资水平。
  - 无上下文建议：鉴于你仅有1年经验且仅有Excel基础，建议优先补齐Data Modeling和SQL技能，这是数据分析师的核心门槛。在Atlanta，薪资预期约为$70k-$90k，但需警惕市场波动，建议通过LinkedIn和行业会议（如BI协会）建立人脉。
- 画像：Marketing / Sales / Finance｜城市=New York｜学历=bachelor｜年限=1｜已有技能=Oracle, Docker, Healthcare（匹配 397 条）
  - RAG 建议（template，3.23s）：基于 397 条匹配岗位，最常要求的技能是 Sales（68%）、Communication（50%）、Marketing（32%）。你目前缺少 Sales、Communication、Marketing，建议优先补 Sales，再补 Communication。该条件下薪资中位数约 $60,508（基于 112 条有薪资岗位，覆盖率 28%）。可参考相似岗位「Business Development Executive」（New York）的要求来准备。
  - 无上下文建议：鉴于你拥有 Oracle 和 Docker 等成熟技术栈，且身处纽约，建议优先补齐 **AWS 基础架构** 或 **Python 数据分析** 技能，以匹配 Marketing 或 Finance 岗位对数据驱动决策的需求。薪资预期可参考 **$120k - $150k**，但需警惕薪资涨幅过快，建议通过 LinkedIn 和 GitHub 积累项目经验。
- 画像：Marketing / Sales / Finance｜城市=Boston｜学历=None｜年限=1｜已有技能=GCP, Supply Chain, Communication, Project Management（匹配 397 条）
  - RAG 建议（rag，1.69s）：鉴于您拥有 GCP、Supply Chain 和 Communication 等基础技能，建议优先补齐 Sales 和 Marketing 技能，这两项在波士顿市场占比最高且匹配度最高。学习路径上，可先利用现有沟通能力快速建立销售基础，再系统学习 CRM 和 Excel 工具以应对高竞争环境。薪资预期方面，基于波士顿地区市场平均水平，您的目标薪资区间约为 $60,508 至 $88,935，但需警惕当前市场薪资偏低的情况，建议通过实习或项目实践验证。
  - 无上下文建议：鉴于您仅有1年经验且已掌握GCP、供应链、沟通及项目管理等基础技能，建议优先补齐**数据分析与业务洞察**能力，这是连接技术与业务的桥梁。在波士顿地区，该岗位对数据敏感度要求较高，可考虑学习SQL或Python基础，以快速提升从数据到决策的转化效率。薪资预期方面，由于您处于起步阶段，建议目标薪资为市场平均值的60%-70%，但需警惕初期薪资涨幅缓慢，建议通过实习或短期项目积累实战经验后再申请正式工作。

## 3. 失败/回退案例

- Marketing / Sales / Finance / New York：salary number not in context: 85,000
- Data Analytics / BI / New York：skills in advice outside context: ['Python']; salary number not in context: 130,000
- Data Analytics / BI / None：skills in advice outside context: ['Power BI']
- Data Science / ML / San Diego：salary number not in context: 150,000; salary number not in context: 180,000
- Data Analytics / BI / Los Angeles：salary number not in context: 95,000
- Data Science / ML / Charlotte：skills in advice outside context: ['Git']; salary number not in context: 180,000
- Marketing / Sales / Finance / Phoenix：salary number not in context: 80,000; salary number not in context: 70,000
- Marketing / Sales / Finance / Seattle：salary number not in context: 60,000
- Data Analytics / BI / None：salary number not in context: 80,000; salary number not in context: 100,000
- Software Engineering / Boston：salary number not in context: 100,000; salary number not in context: 150,000
