"""合成 JD 生成：开发和冒烟测试用（技能、年限、城市已知，便于核对抽取结果）。"""
import random

from .skills_dict import SKILL_NAMES

TITLES = {
    "Data Analytics / BI": ["Data Analyst", "Business Intelligence Analyst", "Reporting Analyst", "Analytics Consultant"],
    "Data Engineering": ["Data Engineer", "ETL Developer", "Analytics Engineer", "Platform Engineer"],
    "Software Engineering": ["Software Engineer", "Backend Developer", "Full Stack Developer", "Mobile Developer"],
    "Data Science / ML": ["Data Scientist", "Machine Learning Engineer", "Applied Scientist", "AI Engineer"],
}
CITIES = ["New York, NY", "San Francisco, CA", "Austin, TX", "Chicago, IL", "Seattle, WA", "Boston, MA", "Denver, CO"]
EDU = ["Bachelor's degree", "Master's degree", None]
REMOTE = [("This is a remote role.", "remote"), ("This is a hybrid role.", "hybrid"), ("This is an on-site role.", "onsite"), (None, None)]

# 注意：填充句里刻意不包含技能词典里的任何别名，保证 ground truth 精确
FILLER = [
    "You will partner with stakeholders across product, marketing and finance to translate business questions into work.",
    "The team owns systems that process large amounts of data every day and powers reporting used by leadership.",
    "We offer competitive compensation, equity, health benefits and a flexible working arrangement.",
    "You will participate in design reviews, mentor junior colleagues and contribute to internal tooling.",
    "Our stack runs on cloud infrastructure with modern engineering practices.",
    "Candidates should be comfortable owning projects end to end and communicating results to non-technical audiences.",
    "We value curiosity, clear written communication and a bias toward measurable impact.",
    "Experience working with cross-functional teams in a fast-paced environment is strongly preferred.",
    "You will help shape team processes and contribute to a culture of learning and feedback.",
    "The role offers opportunities to grow into a broader scope over time.",
]


def make_jds(n: int = 20, seed: int = 42) -> list[dict]:
    rng = random.Random(seed)
    pool = [s for s in SKILL_NAMES if s not in {"R", "Go", "Communication", "Leadership", "Problem Solving"}]
    jobs = []
    for i in range(n):
        role = rng.choice(list(TITLES))
        title = rng.choice(TITLES[role])
        city_state = rng.choice(CITIES)
        city = city_state.split(",")[0]
        skills = rng.sample(pool, rng.choice([2, 3, 4]))
        years = rng.choice([1, 2, 3, 4, 5])
        edu = rng.choice(EDU)
        remote_txt, remote = rng.choice(REMOTE)
        bullets = [
            f"Own the delivery of reliable solutions using {', '.join(skills)}.",
            "Work with partners to improve quality and turnaround on requests.",
            "Write clean, tested code and document processes for the broader team.",
        ]
        reqs = [f"{years}+ years of professional experience in a similar role.", f"Hands-on experience with {', '.join(skills)}."]
        if edu:
            reqs.append(f"{edu} in a related field or equivalent practical experience.")
        desc = (
            f"About the role\nWe are looking for a {title.lower()} to join our team in {city_state}. "
            + (remote_txt + " " if remote_txt else "")
            + "\n\nResponsibilities\n- " + "\n- ".join(bullets)
            + "\n\nRequirements\n- " + "\n- ".join(reqs)
            + "\n\nAbout us\n" + " ".join(rng.choice(FILLER) for _ in range(12))
        )
        jobs.append({
            "job_id": f"synthetic-{i:04d}",
            "title": title,
            "location": city_state,
            "description": desc,
            "true_role": role,
            "true_skills": skills,
            "true_years": years,
            "true_city": city,
            "true_education": {"Bachelor's degree": "bachelor", "Master's degree": "master"}.get(edu),
            "true_remote": remote,
        })
    return jobs
