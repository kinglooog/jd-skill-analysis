"""抽取 prompt 模板。"""
from .skills_dict import SKILL_NAMES, CATEGORIES

SYSTEM_PROMPT = (
    "You extract structured fields from job postings.\n"
    "Rules:\n"
    "- Use ONLY information explicitly stated in the text. If something is not stated, use null.\n"
    "- `skills` must contain only names from the allowed skill list. Put clearly stated technical skills "
    "that are not in the list into `other_skills`.\n"
    "- List ALL explicitly stated skills, including soft skills such as Communication, Leadership, Problem Solving, "
    "Project Management and Agile, when the posting lists them as requirements or responsibilities.\n"
    "- For each skill in `skills`, add one item to `evidence`: {\"skill\": <skill>, \"quote\": <short quote from the text>}.\n"
    "- `min_experience_years` is the minimum years required (e.g. '3+ years' -> 3).\n"
    "- `city` is the city only (no state, no country), e.g. 'New York'.\n"
    "- Return JSON only."
)

USER_TEMPLATE = (
    "# Job title\n{title}\n\n"
    "# Location\n{location}\n\n"
    "# Job posting\n{description}\n\n"
    "# {skills_heading}\n{skill_list}\n\n"
    "Extract the fields as JSON."
)
SKILLS_HEADING_FULL = "Allowed skills (choose from this list)"
SKILLS_HEADING_CANDIDATES = (
    "Skills that appear in the text. Select EVERY skill that the posting requires or mentions in its "
    "responsibilities or qualifications, including soft skills such as Communication, Leadership and "
    "Problem Solving. Do not add any skill that is not in this list"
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
    '"city": "Boston", "remote": "hybrid", '
    '"evidence": [{{"skill": "SQL", "quote": "write SQL queries"}}, {{"skill": "Tableau", "quote": "build dashboards in Tableau"}}]}}}}'
)


def skill_list_text() -> str:
    return "; ".join(SKILL_NAMES)


def build_messages(title: str, location: str, description: str, few_shot: bool = False,
                   skills_text: str | None = None, candidates_mode: bool = False) -> list[dict]:
    skills = skills_text if skills_text is not None else skill_list_text()
    heading = SKILLS_HEADING_CANDIDATES if candidates_mode else SKILLS_HEADING_FULL
    user = USER_TEMPLATE.format(title=title, location=location, description=description, skill_list=skills, skills_heading=heading)
    messages = [{"role": "system", "content": SYSTEM_PROMPT + (
        "\n- `skills` must be a subset of the listed skills: include a skill only if the text clearly requires or uses it."
        if candidates_mode else ""
    )}]
    if few_shot:
        if candidates_mode:
            ex_skills = "SQL; Tableau; Python; AWS; Spark; Excel; Kubernetes; Java; Figma; Salesforce"
            messages.append({"role": "user", "content": FEW_SHOT_USER.format(skill_list=ex_skills)})
        else:
            messages.append({"role": "user", "content": FEW_SHOT_USER.format(skill_list=skills)})
        messages.append({"role": "assistant", "content": FEW_SHOT_ASSISTANT.format(skill_list=skills)})
    messages.append({"role": "user", "content": user})
    return messages


__all__ = ["build_messages", "skill_list_text", "SYSTEM_PROMPT", "CATEGORIES"]
