"""技能词典：规范技能名 → (类别, 别名列表)。

抽取时 LLM 只能从规范名里选（JSON Schema enum），保证统计口径一致。
别名用于：关键词基线、后处理归一、忠实性检查时在原文中找依据。
"""
from dataclasses import dataclass, field
import re


@dataclass(frozen=True)
class Skill:
    name: str
    category: str
    aliases: tuple[str, ...] = field(default_factory=tuple)


_RAW = {
    "语言": {
        "Python": ("python3", "py"),
        "Java": (),
        "JavaScript": ("javascript", "js", "node.js", "nodejs"),
        "TypeScript": (),
        "C++": ("cpp", "c plus plus"),
        "C#": ("c sharp", "csharp", ".net core", "dotnet"),
        "Go": ("golang",),
        "Rust": (),
        "Scala": (),
        "R": ("r language",),
        "MATLAB": (),
        "Swift": (),
        "Kotlin": (),
        "Bash": ("bash", "shell", "shell scripting", "powershell"),
        "SQL": ("structured query language", "t-sql", "tsql", "pl/sql"),
        "PHP": (),
        "Ruby": ("ruby on rails", "rails"),
        "VBA": ("visual basic for applications", "macros"),
    },
    "数据与大数据": {
        "Spark": ("apache spark", "pyspark", "spark sql", "databricks spark"),
        "Hadoop": ("hdfs", "mapreduce"),
        "Hive": (),
        "Kafka": ("apache kafka", "kinesis"),
        "Flink": ("apache flink", "stream processing"),
        "Airflow": ("apache airflow", "dag"),
        "dbt": ("data build tool", "dbt cloud"),
        "Snowflake": (),
        "Databricks": (),
        "Redshift": ("amazon redshift",),
        "BigQuery": ("google bigquery", "big query"),
        "Azure Synapse": ("synapse", "azure data warehouse", "fabric"),
        "Elasticsearch": ("elastic", "elk", "kibana", "logstash"),
        "Redis": (),
        "MongoDB": ("mongo", "nosql", "document database"),
        "PostgreSQL": ("postgres", "psql", "postgre"),
        "MySQL": (),
        "Oracle": ("oracle database", "oracle db"),
        "SQL Server": ("mssql", "microsoft sql server", "t-sql"),
        "Cassandra": (),
        "DynamoDB": ("amazon dynamodb", "dynamo"),
        "Delta Lake": ("delta",),
        "Iceberg": ("apache iceberg",),
        "Trino": ("presto",),
        "Azure Data Factory": ("adf",),
        "AWS Glue": ("glue",),
        "ETL": ("etl pipelines", "data pipelines", "data pipeline", "elt"),
        "Data Modeling": ("data model", "dimensional modeling", "data modeling"),
        "Data Warehousing": ("data warehouse", "dwh", "data warehousing"),
        "Data Lake": ("data lakehouse", "lakehouse", "data lake"),
    },
    "机器学习与AI": {
        "Machine Learning": ("ml", "machine learning models"),
        "Deep Learning": ("neural networks", "deep neural networks", "dl"),
        "PyTorch": (),
        "TensorFlow": ("tf", "keras"),
        "scikit-learn": ("sklearn", "scikit learn"),
        "XGBoost": ("xgboost", "gradient boosting"),
        "LightGBM": (),
        "NLP": ("natural language processing", "text analytics"),
        "Computer Vision": ("cv", "image processing", "object detection"),
        "LLM": ("large language model", "large language models", "llms", "gpt", "chatgpt", "generative ai", "genai"),
        "RAG": ("retrieval augmented generation", "retrieval-augmented generation"),
        "LangChain": ("langchain", "llamaindex", "llama index"),
        "Hugging Face": ("huggingface", "transformers library"),
        "MLOps": ("ml ops", "model deployment", "model serving"),
        "MLflow": (),
        "Feature Engineering": ("feature engineering", "feature extraction"),
        "Recommender Systems": ("recommendation systems", "recommender system", "recommendation engine"),
        "Forecasting": ("time series forecasting", "time series", "forecasting"),
        "Reinforcement Learning": ("rl",),
        "A/B Testing": ("ab testing", "a/b test", "experimentation", "experiment design"),
        "Statistics": ("statistical analysis", "statistical modeling", "hypothesis testing"),
    },
    "云与运维": {
        "AWS": ("amazon web services", "ec2", "s3", "aws"),
        "Azure": ("microsoft azure", "azure cloud"),
        "GCP": ("google cloud platform", "google cloud", "gcp", "bigquery gcp"),
        "Docker": ("containers", "containerization"),
        "Kubernetes": ("k8s", "eks", "aks", "gke"),
        "Terraform": ("infrastructure as code", "iac"),
        "Linux": ("linux administration", "ubuntu", "bash linux"),
        "Git": ("github", "gitlab", "version control"),
        "CI/CD": ("cicd", "continuous integration", "continuous deployment", "ci cd"),
        "Jenkins": (),
        "GitHub Actions": ("github actions", "gha"),
        "Azure DevOps": ("azure devops", "ado"),
        "Ansible": (),
        "Microservices": ("microservice", "micro-services"),
        "REST API": ("rest api", "rest apis", "restful api", "restful services", "api development"),
        "GraphQL": (),
        "gRPC": (),
        "Serverless": ("serverless computing", "aws lambda"),
        "Django": (),
        "Flask": (),
        "FastAPI": ("fast api",),
        "Spring Boot": ("spring boot", "springboot", "java spring"),
        "Node.js": ("nodejs", "node"),
        "React": ("reactjs", "react.js", "react native"),
        "Angular": (),
        "Vue.js": ("vue", "vuejs"),
        "Next.js": ("nextjs",),
        ".NET": ("dotnet", ".net core", "asp.net", "aspnet"),
        "Flutter": (),
        "Android": ("android development", "android sdk"),
        "iOS": ("ios development", "swift ios", "xcode"),
        "Unity": ("unity3d",),
        "HTML/CSS": ("html", "css", "html5", "css3", "responsive design"),
    },
    "分析与BI": {
        "Tableau": (),
        "Power BI": ("powerbi", "pbi", "powerbi desktop"),
        "Looker": ("lookml",),
        "Qlik": ("qlikview", "qliksense", "qlik sense"),
        "Excel": ("microsoft excel", "excel formulas", "advanced excel", "spreadsheet"),
        "Google Sheets": ("sheets", "google sheet"),
        "Data Visualization": ("data viz", "dataviz", "dashboarding", "dashboard development", "dashboards"),
        "Pandas": (),
        "NumPy": ("numpy",),
        "Jupyter": ("jupyter notebook", "notebooks"),
        "Matplotlib": (),
        "Seaborn": (),
        "Plotly": (),
        "SAS": (),
        "SPSS": (),
        "Alteryx": (),
        "Google Analytics": ("ga4", "google analytics 4", "adobe analytics"),
        "Customer Data Platform": ("segment.com", "twilio segment", "cdp"),
        "Web Analytics": ("web analytics", "digital analytics"),
        "Data Mining": ("data mining",),
    },
    "产品与设计": {
        "Product Management": ("product manager", "pm", "product owner", "product strategy"),
        "Project Management": ("project manager", "program management", "project management"),
        "Agile": ("agile methodology", "agile development", "scrum", "kanban"),
        "Jira": ("confluence", "jira confluence"),
        "Figma": ("sketch", "adobe xd", "figma design"),
        "UX Research": ("user research", "usability testing", "user interviews"),
        "UX/UI Design": ("ux design", "ui design", "user experience design", "user interface design", "interaction design"),
        "Wireframing": ("wireframes", "prototyping", "prototype", "mockups"),
        "Design Systems": ("design system", "component library"),
    },
    "领域与职能": {
        "Finance": ("financial analysis", "financial modeling", "valuation", "fp&a"),
        "Accounting": ("accountant", "bookkeeping", "audit"),
        "Healthcare": ("healthcare", "clinical", "pharma", "biotech", "medical"),
        "Marketing": ("digital marketing", "growth marketing", "content marketing", "brand marketing"),
        "SEO": ("search engine optimization", "sem", "search engine marketing"),
        "Social Media": ("social media marketing", "social media management"),
        "CRM": ("salesforce", "hubspot", "customer relationship management", "crm systems"),
        "Customer Success": ("customer success", "account management", "customer support"),
        "Sales": ("business development", "sales", "b2b sales"),
        "Risk Management": ("risk", "fraud detection", "fraud", "compliance", "aml"),
        "Trading": ("quantitative trading", "quant", "fixed income", "derivatives"),
        "Cybersecurity": ("cyber security", "information security", "infosec", "penetration testing", "security engineer", "security analyst"),
        "Network Engineering": ("network engineer", "network engineering", "network administration", "cisco", "tcp/ip"),
        "Blockchain": ("web3", "smart contracts", "solidity", "ethereum"),
        "Software Testing": ("qa", "quality assurance", "manual testing", "test cases"),
        "Test Automation": ("selenium", "automated testing", "cypress", "playwright", "unit testing"),
        "SAP": ("erp", "sap", "oracle erp"),
        "Supply Chain": ("logistics", "procurement", "inventory management"),
        "Bioinformatics": ("genomics", "biostatistics", "computational biology"),
        "Communication": ("written communication", "verbal communication", "presentation skills", "stakeholder communication"),
        "Leadership": ("team leadership", "people management", "mentoring", "managing teams"),
        "Problem Solving": ("critical thinking", "analytical thinking", "troubleshooting"),
        "Stakeholder Management": ("stakeholder management", "cross-functional collaboration", "business partnering"),
    },
}

SKILLS: dict[str, Skill] = {}
for category, items in _RAW.items():
    for name, aliases in items.items():
        SKILLS[name] = Skill(name=name, category=category, aliases=tuple(a.lower() for a in aliases))

SKILL_NAMES: tuple[str, ...] = tuple(SKILLS.keys())
CATEGORIES: tuple[str, ...] = tuple(_RAW.keys())

# 别名 → 规范名（含规范名本身的小写形式），用于后处理归一
ALIASES: dict[str, str] = {}
for skill in SKILLS.values():
    ALIASES[skill.name.lower()] = skill.name
    for alias in skill.aliases:
        ALIASES.setdefault(alias, skill.name)


def normalize_skill(text: str) -> str | None:
    """把任意写法归一成规范技能名；找不到返回 None。"""
    key = text.strip().lower()
    if key in ALIASES:
        return ALIASES[key]
    return None


# 这些词在英文里也是普通词，必须按"技术写法"精确匹配（区分大小写）：
#   Spark / Airflow / React / Rust / ML / Hive / Snowflake / Flask / Angular / Unity  → 首字母大写才算
#   R / Go / JS                                                                   → 全大写才算
# 这样 "spark plug"、"5 ml"、"react quickly"、"go to market"、"Vue.js" 都不会误命中。
TITLE_CASE_ALIASES = {"rust", "spark", "airflow", "hive", "snowflake", "flask", "react", "angular", "unity", "go"}
UPPER_CASE_ALIASES = {"r", "js", "ml"}


def _alias_form(alias: str) -> tuple[str, bool]:
    """返回 (用于匹配的字符串, 是否区分大小写)。"""
    if alias in UPPER_CASE_ALIASES:
        return alias.upper(), True
    if alias in TITLE_CASE_ALIASES:
        return alias.capitalize(), True
    return alias, False


def _remove_covered(candidates: list[str], text: str) -> list[str]:
    """去掉"只出现在更长技能名内部"的候选，例如只提到了 Azure Data Factory 时不再单独算 Azure。"""
    low = text.lower()
    keep = []
    for s in candidates:
        covered = False
        s_positions = [m.start() for m in re.finditer(re.escape(s.lower()), low)]
        for t in candidates:
            if t == s or s.lower() not in t.lower():
                continue
            t_spans = [(m.start(), m.start() + len(t)) for m in re.finditer(re.escape(t.lower()), low)]
            if t_spans and all(any(a <= ps < b for a, b in t_spans) for ps in s_positions):
                covered = True
                break
        if not covered:
            keep.append(s)
    return keep


def candidate_skills(text: str, cap: int = 20) -> list[str]:
    """关键词候选：按在原文中首次出现的位置排序，返回规范技能名（去重，最多 cap 个）。

    用途：给 LLM 一个很小的候选集，让它做"受限选择"而不是"开放列举"。
    """
    first_pos: dict[str, int] = {}
    low = text.lower()
    for alias, canonical in ALIASES.items():
        form, case_sensitive = _alias_form(alias)
        pattern = r"(?<![a-zA-Z0-9])" + re.escape(form) + r"(?![a-zA-Z0-9])"
        m = re.search(pattern, text if case_sensitive else low)
        if m:
            pos = m.start()
            if canonical not in first_pos or pos < first_pos[canonical]:
                first_pos[canonical] = pos
    ordered = sorted(first_pos, key=lambda s: first_pos[s])
    ordered = _remove_covered(ordered, text)
    return ordered[:cap]


def keyword_hits(text: str) -> set[str]:
    """关键词基线：在原文中查找所有技能及其别名（词边界近似：前后不是字母数字）。"""
    import re

    low = text.lower()
    hits: set[str] = set()
    for alias, canonical in ALIASES.items():
        form, case_sensitive = _alias_form(alias)
        pattern = r"(?<![a-zA-Z0-9])" + re.escape(form) + r"(?![a-zA-Z0-9])"
        if re.search(pattern, text if case_sensitive else low):
            hits.add(canonical)
    return hits


if __name__ == "__main__":
    print(f"{len(SKILLS)} skills in {len(CATEGORIES)} categories, {len(ALIASES)} aliases")
    for c in CATEGORIES:
        print(f"  {c}: {sum(1 for s in SKILLS.values() if s.category == c)}")
