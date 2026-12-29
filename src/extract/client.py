"""抽取客户端：调用本地 llama-server（OpenAI 兼容），约束解码 + Pydantic 校验 + 重试。

两种技能模式：
- candidates（默认）：先用关键词从原文找候选技能，JSON Schema 的 enum 按候选动态生成，
  语法强制模型只能"在候选里选"，最多 max_skills 个。小模型做受限选择远比开放列举稳。
- full：enum 用完整词典（开放列举），仅作消融对照。
"""
import json
import time

from openai import OpenAI

from .prompts import build_messages
from .schema import Extraction, ValidationError, extraction_schema
from .skills_dict import candidate_skills

NONE_SENTINEL = "__none__"


class ExtractClient:
    def __init__(self, base_url: str, *, thinking: bool = False, few_shot: bool = True,
                 use_schema: bool = True, skills_mode: str = "candidates", max_skills: int = 15,
                 max_tokens: int = 200, max_retries: int = 3, timeout: float = 300.0):
        self.client = OpenAI(base_url=base_url.rstrip("/") + "/v1", api_key="EMPTY", timeout=timeout, max_retries=0)
        self.thinking = thinking
        self.few_shot = few_shot
        self.use_schema = use_schema
        self.skills_mode = skills_mode
        self.max_skills = max_skills
        self.max_tokens = max_tokens
        self.max_retries = max_retries

    def _extra_body(self, job: dict) -> tuple[dict, list[str]]:
        """按这条 JD 动态生成 schema（候选模式）；返回 extra_body 与候选列表。"""
        candidates = candidate_skills(job.get("description") or "", cap=30) if self.skills_mode == "candidates" else []
        body: dict = {"chat_template_kwargs": {"enable_thinking": self.thinking}}
        if self.use_schema:
            enum = candidates or [NONE_SENTINEL]
            schema = extraction_schema(skill_enum=enum, max_skills=max(1, min(self.max_skills, len(enum))))
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "extraction", "strict": True, "schema": schema}}
        return body, candidates

    def _messages(self, job: dict, candidates: list[str]) -> list[dict]:
        title, location, desc = job["title"], job.get("location") or "Not stated", job["description"]
        if candidates:
            return build_messages(title, location, desc, few_shot=self.few_shot, skills_text="; ".join(candidates), candidates_mode=True)
        return build_messages(title, location, desc, few_shot=self.few_shot, candidates_mode=bool(candidates) or self.skills_mode == "candidates")

    def extract(self, job: dict) -> dict:
        """抽取一条 JD，返回记录（含耗时/token/错误），不抛异常。"""
        extra_body, candidates = self._extra_body(job)
        messages = self._messages(job, candidates)
        record = {"job_id": job["job_id"], "ok": False, "attempt": 0, "data": None, "raw": None, "candidates": candidates,
                  "prompt_tokens": 0, "completion_tokens": 0, "latency_ms": 0, "error": None}
        t0 = time.time()
        attempt = 0
        while attempt < self.max_retries:
            attempt += 1
            record["attempt"] = attempt
            try:
                resp = self.client.chat.completions.create(
                    model="local", messages=messages, temperature=0, max_tokens=self.max_tokens, extra_body=extra_body,
                )
                raw = resp.choices[0].message.content or ""
                record.update(raw=raw, prompt_tokens=resp.usage.prompt_tokens if resp.usage else 0,
                              completion_tokens=resp.usage.completion_tokens if resp.usage else 0)
                try:
                    obj = json.loads(raw)
                    if isinstance(obj.get("skills"), list):
                        obj["skills"] = [s for s in obj["skills"] if s != NONE_SENTINEL]
                    if isinstance(obj.get("evidence"), list):
                        obj["evidence"] = [e for e in obj["evidence"] if isinstance(e, dict) and e.get("skill") != NONE_SENTINEL]
                    record["data"] = Extraction.model_validate(obj).model_dump()
                    record["ok"], record["error"] = True, None
                    break
                except (ValidationError, json.JSONDecodeError, AttributeError, TypeError) as exc:
                    # 不把原始输出拼回对话（可能很长，会撑爆槽位上下文）；只给一句简短纠正提示
                    record["error"] = f"validation: {str(exc)[:200]}"
                    messages = messages + [{"role": "user", "content":
                        "Your last answer was invalid or too long. Return only a compact JSON object; "
                        "list at most the skills that are clearly required."}]
            except Exception as exc:  # noqa: BLE001  网络/服务端错误
                record["error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
                if "exceeds the available context" in record["error"]:
                    break  # 上下文不够，重试无意义
                time.sleep(min(2 ** attempt, 8))
        record["latency_ms"] = int((time.time() - t0) * 1000)
        return record
