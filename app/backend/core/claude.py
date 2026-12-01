# -*- coding: utf-8 -*-
"""
Gọi Claude cho mọi loại video
=============================
Hai cách, chọn trong Cài đặt: API key (SDK anthropic) hoặc Claude Code CLI đã đăng nhập; model chọn trong Cài đặt.
  structured(...)  trả JSON đúng schema (structured outputs)
  research(...)    câu trả lời chữ có tra cứu web (trend, tin mới)
  meter(...)       đếm token + quy ra USD cho mọi lần gọi trong một việc (viết kịch bản, sửa cảnh…)
"""
import contextlib
import contextvars
import datetime
import json
import os
import shutil
import subprocess
import tempfile

# Giá USD / 1 triệu token (platform.claude.com/docs/en/about-claude/pricing, 10/2026):
# in = đầu vào thường, cw = ghi cache 5 phút, cw1h = ghi cache 1 giờ, cr = đọc cache, out = đầu ra.
MODELS = [
    {"id": "claude-opus-5-5", "label": "Claude Opus 5.5", "hint": "Mặc định: viết hay, giá vừa",
     "price": {"in": 4.0, "cw": 5.0, "cw1h": 8.0, "cr": 0.20, "out": 20.0}},
    {"id": "claude-fable-5-1", "label": "Claude Fable 5.1", "hint": "Mạnh nhất, đắt gấp 2,5 lần Opus",
     "price": {"in": 10.0, "cw": 12.5, "cw1h": 20.0, "cr": 0.25, "out": 50.0}},
    {"id": "claude-sonnet-5-5", "label": "Claude Sonnet 5.5", "hint": "Rẻ bằng nửa Opus, viết vẫn tốt",
     "price": {"in": 2.0, "cw": 2.5, "cw1h": 4.0, "cr": 0.10, "out": 10.0}},
    {"id": "claude-haiku-5-5", "label": "Claude Haiku 5.5", "hint": "Rất rẻ và nhanh, kịch bản đơn giản hơn",
     "price": {"in": 0.10, "cw": 0.125, "cw1h": 0.20, "cr": 0.01, "out": 0.50},
     "price_long": {"in": 0.50, "cw": 0.625, "cw1h": 1.0, "cr": 0.05, "out": 2.50}},   # prompt > 100K token
]
DEFAULT_MODEL = MODELS[0]["id"]
WEB_SEARCH_USD = 10.0 / 1000            # mỗi lần tìm kiếm web
NO_FALLBACK = ("claude-haiku-5-5",)     # model không có fallback phía máy chủ


class ClaudeError(RuntimeError):
    pass


def available_providers(api_key=None):
    out = []
    if api_key or os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN"):
        out.append("api")
    if shutil.which("claude"):
        out.append("cli")
    return out


def model_id():
    """Model đang chọn trong Cài đặt (đọc mỗi lần gọi: đổi model không cần khởi động lại)."""
    from .settings import read_config
    m = read_config()["claude"].get("model") or DEFAULT_MODEL
    return m if any(x["id"] == m for x in MODELS) else DEFAULT_MODEL


def _fallback(model):
    return {} if model in NO_FALLBACK else {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}


# ----------------------------------------------------------------- đếm token / chi phí
_METER = contextvars.ContextVar("claude_meter", default=None)


def price_of(model):
    return next((m for m in MODELS if m["id"] == model), None)


def cost_usd(model, inp, out, cache_read=0, cache_write=0, cache_write_1h=0, searches=0):
    m = price_of(model) or price_of(DEFAULT_MODEL)
    p = m["price"]
    if m.get("price_long") and inp + cache_read + cache_write + cache_write_1h > 100000:
        p = m["price_long"]
    return (inp * p["in"] + out * p["out"] + cache_read * p["cr"] + cache_write * p["cw"]
            + cache_write_1h * p["cw1h"]) / 1e6 + searches * WEB_SEARCH_USD


def _u(obj, key):
    v = obj.get(key) if isinstance(obj, dict) else getattr(obj, key, None)
    return v or 0


def _record(provider, model, purpose, usage, cost=None):
    """Ghi một lần gọi vào bộ đếm của việc đang chạy (nếu có)."""
    rows = _METER.get()
    if rows is None or usage is None:
        return
    cc = _u(usage, "cache_creation")
    w1h = _u(cc, "ephemeral_1h_input_tokens") if cc else 0
    stu = _u(usage, "server_tool_use")
    row = {"purpose": purpose, "provider": provider, "model": model,
           "input": _u(usage, "input_tokens"), "output": _u(usage, "output_tokens"),
           "cache_read": _u(usage, "cache_read_input_tokens"),
           "cache_write": _u(usage, "cache_creation_input_tokens"),
           "searches": _u(stu, "web_search_requests") if stu else 0}
    if cost is None:
        cost = cost_usd(model, row["input"], row["output"], row["cache_read"], row["cache_write"] - w1h, w1h,
                        row["searches"])
    row["cost"] = round(float(cost), 6)
    rows.append(row)


@contextlib.contextmanager
def meter():
    """Gom mọi lần gọi Claude trong khối with (cùng luồng) vào một danh sách; xong thì add_usage() vào dự án."""
    rows = []
    tok = _METER.set(rows)
    try:
        yield rows
    finally:
        _METER.reset(tok)


def add_usage(project, action, rows):
    """Cộng một việc (vd. "Viết kịch bản") vào lịch sử chi phí của dự án, giữ 50 việc gần nhất."""
    if not rows:
        return
    tot = {k: sum(c[k] for c in rows) for k in ("input", "output", "cache_read", "cache_write", "searches")}
    hist = project.setdefault("usage", [])
    hist.append(dict(action=action, at=datetime.datetime.now().isoformat(timespec="seconds"),
                     models=sorted({c["model"] for c in rows}), providers=sorted({c["provider"] for c in rows}),
                     calls=rows, cost=round(sum(c["cost"] for c in rows), 6), **tot))
    del hist[:-50]


@contextlib.contextmanager
def track(pid, action):
    """meter() cho một việc của dự án pid; lỗi giữa chừng vẫn ghi phần token đã tốn."""
    from . import store
    with meter() as rows:
        try:
            yield rows
        finally:
            if rows:
                store.update(pid, lambda q: add_usage(q, action, rows))


def _structured_api(messages, system, schema, api_key=None, purpose=""):
    import anthropic

    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    model = model_id()
    # stream + get_final_message: kịch bản dài, tránh timeout HTTP
    with client.beta.messages.stream(
        model=model,
        max_tokens=64000,
        system=system,
        messages=messages,
        output_config={"effort": "high", "format": {"type": "json_schema", "schema": schema}},
        **_fallback(model),
    ) as stream:
        msg = stream.get_final_message()
    _record("api", msg.model or model, purpose, msg.usage)
    if msg.stop_reason == "refusal":
        raise ClaudeError("Claude từ chối yêu cầu này. Hãy thử diễn đạt ý tưởng khác.")
    if msg.stop_reason == "max_tokens":
        raise ClaudeError("Kịch bản quá dài, bị cắt giữa chừng. Hãy giảm thời lượng video.")
    text = next(b.text for b in msg.content if b.type == "text")
    return json.loads(text)


def _cli_record(out, purpose):
    """Claude Code tự tính chi phí theo giá niêm yết (total_cost_usd); dùng gói đăng ký thì đây là số quy đổi."""
    models = list((out.get("modelUsage") or {}).keys())
    _record("cli", models[0] if models else model_id(), purpose, out.get("usage") or {},
            cost=out.get("total_cost_usd") or 0)


def _structured_cli(messages, system, schema, purpose=""):
    # Claude Code không nhận lịch sử hội thoại: gộp các lượt thành một prompt
    prompt = "\n\n".join(("[%s]\n%s" % (m["role"], m["content"])) if i else m["content"]
                         for i, m in enumerate(messages))
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(system)
        sys_path = f.name
    try:
        cmd = [shutil.which("claude"), "-p", "--output-format", "json",
               "--json-schema", json.dumps(schema), "--system-prompt-file", sys_path,
               "--tools", "", "--model", model_id()]
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True,
                           encoding="utf-8", timeout=900)
    finally:
        os.remove(sys_path)
    try:
        out = json.loads(r.stdout)
    except ValueError:
        raise ClaudeError("Claude Code không trả kết quả hợp lệ: %s" % (r.stderr or r.stdout)[-400:])
    _cli_record(out, purpose)
    if out.get("is_error") or not out.get("structured_output"):
        raise ClaudeError("Claude Code báo lỗi: %s" % (out.get("result") or "")[-400:])
    return out["structured_output"]


def structured(messages, system, schema, provider, api_key=None, purpose=""):
    """messages [{role, content}] -> object JSON đúng schema. purpose: tên bước, hiện trong bảng chi phí."""
    if provider == "api":
        return _structured_api(messages, system, schema, api_key, purpose)
    if provider == "cli":
        return _structured_cli(messages, system, schema, purpose)
    raise ClaudeError("Chưa có cách gọi Claude: cài Claude Code hoặc nhập API key.")


def _research_api(prompt, api_key=None, purpose=""):
    import anthropic

    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    model = model_id()
    messages = [{"role": "user", "content": prompt}]
    for _ in range(3):                    # pause_turn: tìm kiếm dài, gửi lại để Claude làm tiếp
        msg = client.beta.messages.create(
            model=model,
            max_tokens=16000,
            messages=messages,
            tools=[{"type": "web_search_20260209", "name": "web_search", "max_uses": 6,
                    "user_location": {"type": "approximate", "country": "VN"}}],
            output_config={"effort": "low"},
            **_fallback(model),
        )
        _record("api", msg.model or model, purpose, msg.usage)
        if msg.stop_reason != "pause_turn":
            break
        messages = messages + [{"role": "assistant", "content": msg.content}]
    if msg.stop_reason == "refusal":
        return ""
    return "\n".join(b.text for b in msg.content if b.type == "text").strip()


def _research_cli(prompt, purpose=""):
    cmd = [shutil.which("claude"), "-p", "--output-format", "json", "--tools", "WebSearch",
           "--allowedTools", "WebSearch", "--model", model_id()]
    r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8", timeout=300)
    out = json.loads(r.stdout)
    _cli_record(out, purpose)
    return "" if out.get("is_error") else (out.get("result") or "").strip()


def research(prompt, provider, api_key=None, purpose="Tra trend trên web"):
    """Câu trả lời chữ có tra cứu web; lỗi thì trả "" để việc chính vẫn chạy tiếp."""
    try:
        if provider == "api":
            return _research_api(prompt, api_key, purpose)
        if provider == "cli":
            return _research_cli(prompt, purpose)
    except Exception as exc:                                       # noqa: BLE001
        print("tra cứu web lỗi:", exc)
    return ""
