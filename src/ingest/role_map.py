"""标题规范化与岗位族规则映射（分析以规则结果为准；LLM 的 role_family 只作对照）。

规则 = (岗位族, 包含关键词, 排除关键词)。顺序即优先级，越具体的越靠前。
排除词来自真实数据里的误分案例（行为分析师、景观建筑师、结构设计工程师、GMP 研究员等）。
"""
import re

ROLES = (
    "Software Engineering", "Data Engineering", "Data Science / ML", "Data Analytics / BI",
    "Product / Project", "Design", "Marketing / Sales / Finance", "Other",
)

DESIGN_KW = ["ux", "ui/", "ui ", "ui-", "user experience", "user interface", "user research", "graphic design",
             "product design", "visual design", "web design", "interaction design", "motion design", "brand design",
             "creative director", "art director", "designer"]
DESIGN_EX = ["engineer", "architect", "interior", "industrial", "landscape", "structural", "civil", "mechanical",
             "electrical", "curriculum", "instructional", "set design", "travel", "floral", "nail", "hair", "kitchen",
             "bath", "fashion", "furniture", "lighting", "precast", "highway", "drafter", "cad"]

ROLE_RULES: list[tuple[str, list[str], list[str]]] = [
    ("Design", DESIGN_KW, DESIGN_EX),
    ("Product / Project", ["product manager", "product owner", "product management", "project manager", "program manager",
                           "project management", "technical program", "scrum master", "product lead", "head of product"], []),
    ("Marketing / Sales / Finance", ["marketing", "seo", "sales", "account manager", "account executive", "finance",
                                     "financial", "accountant", "customer success", "business development", "growth",
                                     "brand", "content", "crm", "revenue", "controller", "audit", "tax", "banking",
                                     "investment", "recruit", "human resources", "compensation", "underwriter"], ["engineer"]),
    ("Data Engineering", ["data engineer", "etl", "pipeline", "databricks", "snowflake", "dbt", "analytics engineer",
                          "data platform", "big data", "data warehouse", "data infrastructure", "data architect"], []),
    ("Data Science / ML", ["data scien", "machine learning", "ml engineer", "artificial intelligence", " ai ", "nlp",
                           "research scientist", "deep learning", "computer vision", "data scientist", "mlops"],
     ["gmp", "nuclear", "physicist", "chemist", "biology", "biolog", "clinical", "laboratory", " lab ", "scientist ii",
      "research scientist i", "environmental", "materials"]),
    ("Data Analytics / BI", ["data analyst", "business intelligence", "bi analyst", "bi developer", "analytics",
                             "reporting", "tableau", "power bi", "insight", "analyst"],
     ["behavior", "receivable", "payable", "billing", "claims", "underwrit", "insurance", "policy", "political",
      "geospatial", "credit", "collections", "resolution analyst", "compliance", "risk analyst", "benefits", "payroll",
      "nurse", "clinical", "pharmacy", "real estate", "title", "mortgage"]),
]
SOFTWARE_KW = ["software engineer", "software developer", "developer", "backend", "back end", "frontend", "front end",
               "full stack", "full-stack", "mobile", "devops", "sre", "site reliability", "web developer", "programmer",
               "software architect", "solutions architect", "cloud architect", "cloud engineer", " qa ", "quality assurance",
               "test engineer", "engineer"]
SOFTWARE_EX = ["mechanical", "electrical", "civil", "chemical", "industrial", "hardware", "process engineer",
               "manufacturing", "quality engineer", "sales engineer", "field engineer", "support engineer", "maintenance",
               "landscape", "architect", "design engineer", "project engineer", "structural", "biomedical", "aerospace",
               "flight", "nuclear", "environmental", "construction", "reliability engineer", "validation", "manufactur",
               "building engineer", "geotechnical", "vice president", "vp ", "chief engineer", "facility", "facilities",
               "stationary", "hvac", "plumbing", "mining", "petroleum", "agricultural"]

SENIORITY_RULES: list[tuple[str, list[str]]] = [
    ("intern", ["intern", "co-op", "coop"]),
    ("lead", ["lead", "principal", "staff", "head of", "director", "chief"]),
    ("senior", ["senior", "sr.", "sr ", "sr/"]),
    ("entry", ["junior", "jr.", "jr ", "entry", "associate", "graduate"]),
]


def normalize_title(title: str) -> str:
    t = (title or "").lower()
    t = re.sub(r"\s*\|\s.*$", "", t)               # 去掉 "| Company" 之类
    t = re.sub(r"\s*[\(\[\{].*?[\)\]\}]", "", t)   # 去掉括号内容
    t = re.sub(r"[^a-z0-9/+#\. ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def map_role(title: str) -> str:
    t = " " + normalize_title(title) + " "
    for role, kws, exs in ROLE_RULES:
        if any(k in t for k in kws) and not any(x in t for x in exs):
            return role
    if any(k in t for k in SOFTWARE_KW) and not any(x in t for x in SOFTWARE_EX):
        return "Software Engineering"
    return "Other"


def map_seniority(title: str) -> str | None:
    t = " " + normalize_title(title) + " "
    for level, kws in SENIORITY_RULES:
        if any(k in t for k in kws):
            return level
    return None
