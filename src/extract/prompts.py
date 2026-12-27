"""抽取 prompt 模板。"""
from .skills_dict import SKILL_NAMES, CATEGORIES

SYSTEM_PROMPT = (
    "You extract structured fields from job postings.\n"
    "Rules:\n"
    "- Use ONLY information explicitly stated in the text. If something is not stated, use null.\n"
    "- `skills` must contain only names from the allowed skill list. Put clearly stated technical skills "
    "that are not in the list into `other_skills`.\n"
    "- For every skill in `skills`, put a short quote (<= 12 words) from the text that proves it into `evidence`.\n"
    "- `min_experience_years` is the minimum years required (e.g. '3+ years' -> 3).\n"
    "- `city` is the city only (no state, no country), e.g. 'New York'.\n"
    "- Return JSON only."
)

USER_TEMPLATE = (
    "# Job title\n{title}\n\n"
    "# Location\n{location}\n\n"
    "# Job posting\n{description}\n\n"
    "# Allowed skills (choose from this list)\n{skill_list}\n\n"
    "Extract the fields as JSON."
)

# few-shot 示例：一条短 JD 与正确输出
FEW_SHOT_USER = (
    "# Job title\nData Analyst\n\n# Location\nBoston, MA\n\n"
    "# Job posting\nWe are hiring a Data Analyst with 2+ years of experience. You will build dashboards in Tableau, "
    "write SQL queries, and analyze marketing data. Bachelor's degree required. This is a hybrid role.\n\n"
    "# Allowed skills (choose from this list)\n{skill_list}\n\nExtract the fields as JSON."
)
FEW_SHOT_ASSISTANT = (
    '{{"role_family": "Data Analytics / BI", "seniority": null, "skills": ["SQL", "Tableau"], "other_skills": [], '
    '"education": "bachelor", "min_experience_years": 2, "salary_min": null, "salary_max": null, "salary_period": null, '
    '"city": "Boston", "remote": "hybrid", "evidence": {{"SQL": "write SQL queries", "Tableau": "build dashboards in Tableau"}}}}'
)


def skill_list_text() -> str:
    return "; ".join(SKILL_NAMES)


def build_messages(title: str, location: str, description: str, few_shot: bool = False) -> list[dict]:
    skills = skill_list_text()
    user = USER_TEMPLATE.format(title=title, location=location, description=description, skill_list=skills)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    if few_shot:
        messages.append({"role": "user", "content": FEW_SHOT_USER.format(skill_list=skills)})
        messages.append({"role": "assistant", "content": FEW_SHOT_ASSISTANT.format(skill_list=skills)})
    messages.append({"role": "user", "content": user})
    return messages


__all__ = ["build_messages", "skill_list_text", "SYSTEM_PROMPT", "CATEGORIES"]
