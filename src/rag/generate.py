"""RAG 建议生成：调用独立 llama-server（8081 端口），约束解码 + 校验重试 + 模板回退。"""
import json
import time

from ..common import get_logger
from ..extract.server import LlamaServer
from .context import build_context
from .prompts import NONE_SENTINEL, build_naive_messages, build_rag_messages, rag_schema
from .validate import template_advice, validate_advice

log = get_logger(__name__)


def _call(base_url: str, messages: list[dict], schema: dict, max_tokens: int = 512) -> tuple[str, float]:
    from openai import OpenAI

    client = OpenAI(base_url=base_url.rstrip("/") + "/v1", api_key="EMPTY", timeout=180, max_retries=0)
    t = time.time()
    resp = client.chat.completions.create(
        model="local", messages=messages, temperature=0, max_tokens=max_tokens,
        extra_body={
            "response_format": {"type": "json_schema", "json_schema": {"name": "advice", "strict": True, "schema": schema}},
            "chat_template_kwargs": {"enable_thinking": False},
        },
    )
    return resp.choices[0].message.content or "", time.time() - t


def _clean(obj: dict) -> dict:
    obj["focus_skills"] = [s for s in (obj.get("focus_skills") or []) if s and s != NONE_SENTINEL]
    obj["cited"] = [c for c in (obj.get("cited") or []) if c and c != NONE_SENTINEL]
    return obj


def profile_line(profile: dict) -> str:
    parts = [f"岗位族={profile.get('role_family')}"]
    if profile.get("city"):
        parts.append(f"城市={profile['city']}")
    if profile.get("education"):
        parts.append(f"学历={profile['education']}")
    if profile.get("years") is not None:
        parts.append(f"工作年限={profile['years']}年")
    skills = profile.get("user_skills") or []
    parts.append("已有技能=" + (", ".join(skills) if skills else "无"))
    return "；".join(parts)


def generate_advice(profile: dict, stats: dict, similar_jds: list[dict], cfg: dict, *, base_url: str | None = None,
                    use_gpu: bool | None = None, force_template: bool = False, max_retries: int = 2) -> dict:
    """生成个性化建议。返回 {advice, focus_skills, cited, source: 'rag'|'template', latency_s, errors, info}。"""
    info = build_context(profile, stats, similar_jds)
    tpl = template_advice(profile, stats, similar_jds)
    if force_template:
        out = dict(tpl)
        out.update(latency_s=0.0, info=info)
        return out

    own_server = base_url is None
    server = None
    t0 = time.time()
    try:
        if own_server:
            port = int(cfg["llm"].get("rag_port", 8081))
            server = LlamaServer(cfg, n_parallel=1, use_gpu=use_gpu, port=port, ctx_size=4096)
            try:
                base_url = server.start()
            except Exception as exc:  # noqa: BLE001
                log.warning("RAG llama-server 启动失败，回退模板: %s", exc)
                out = dict(tpl)
                out.update(latency_s=0.0, info=info, errors=[f"server_error: {str(exc)[:200]}"])
                return out
        schema = rag_schema(info["allowed_skills"], info["citations"])
        messages = build_rag_messages(info["context"])
        last_errors: list[str] = []
        for attempt in range(1, max_retries + 1):
            raw, _ = _call(base_url, messages, schema)
            try:
                obj = json.loads(raw)
                if not isinstance(obj, dict):
                    raise ValueError("not a JSON object")
            except Exception as exc:  # noqa: BLE001
                last_errors = [f"invalid_json: {str(exc)[:120]}"]
                messages = messages + [{"role": "user", "content": "上一轮输出不是合法 JSON。只返回合法的 JSON 对象。"}]
                continue
            obj = _clean(obj)
            ok, errors = validate_advice(obj, info)
            if ok:
                out = dict(obj)
                out.update(source="rag", latency_s=round(time.time() - t0, 2), errors=[], info=info)
                return out
            last_errors = errors
            messages = messages + [{"role": "user", "content":
                "上一轮输出不符合要求：" + "; ".join(errors[:5]) + "。请只使用 CONTEXT 中的信息，返回修正后的 JSON。"}]
        out = dict(tpl)
        out.update(latency_s=round(time.time() - t0, 2), info=info, errors=last_errors)
        return out
    finally:
        if own_server and server:
            server.stop()


def generate_naive_advice(profile: dict, base_url: str, all_skills: list[str], max_tokens: int = 512) -> dict:
    """消融用：不给检索/统计上下文，直接让模型按用户画像给建议。"""
    schema = rag_schema(all_skills, [])
    messages = build_naive_messages(profile_line(profile))
    t0 = time.time()
    raw, _ = _call(base_url, messages, schema, max_tokens=max_tokens)
    try:
        obj = _clean(json.loads(raw))
        if not isinstance(obj, dict):
            raise ValueError("not object")
    except Exception as exc:  # noqa: BLE001
        return {"advice": "", "focus_skills": [], "cited": [], "source": "naive", "latency_s": round(time.time() - t0, 2), "errors": [str(exc)[:120]]}
    return {"advice": str(obj.get("advice") or ""), "focus_skills": obj.get("focus_skills") or [], "cited": obj.get("cited") or [],
            "source": "naive", "latency_s": round(time.time() - t0, 2), "errors": []}
