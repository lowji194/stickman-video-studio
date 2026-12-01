# -*- coding: utf-8 -*-
"""
config.json (chỉ nằm trên máy, không đưa vào git, không bao giờ in khoá ra log)
  {"claude": {provider, api_key}, "tts": {"default": {...}, "providers": {id: {field: value}}}}
"""
import json
import os

from pydantic import BaseModel

from . import claude
from .store import DATA

CONFIG = os.path.join(DATA, "config.json")
DEFAULT_TTS = {"provider": "edge", "voice": "vi-VN-NamMinhNeural", "speed": 1.0}


class TtsChoice(BaseModel):
    provider: str = "edge"
    voice: str = "vi-VN-NamMinhNeural"
    speed: float = 1.0
    model: str = ""           # model riêng của dự án (ElevenLabs: "eleven_v4"…); "" = theo Cài đặt


def read_config():
    """Bản cũ (api_key/provider ở gốc) được chuyển sang khoá "claude"."""
    cfg = {}
    if os.path.exists(CONFIG):
        with open(CONFIG, encoding="utf-8") as f:
            cfg = json.load(f)
    if "claude" not in cfg:
        cfg["claude"] = {"provider": cfg.pop("provider", "auto"), "api_key": cfg.pop("api_key", "")}
    cfg.setdefault("tts", {})
    cfg["tts"].setdefault("default", dict(DEFAULT_TTS))
    cfg["tts"].setdefault("providers", {})
    return cfg


def write_config(cfg):
    os.makedirs(DATA, exist_ok=True)
    tmp = CONFIG + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=1)
    os.replace(tmp, CONFIG)


def provider_and_key():
    """Cách gọi Claude đang dùng: (provider "api" | "cli", api_key hoặc None)."""
    c = read_config()["claude"]
    key = c.get("api_key") or None
    avail = claude.available_providers(key)
    want = c.get("provider", "auto")
    if want in avail:
        return want, key
    if not avail:
        raise claude.ClaudeError(
            "Chưa kết nối Claude. Mở Cài đặt để nhập Anthropic API key, hoặc cài và đăng nhập Claude Code.")
    return avail[0], key


def tts_cfg(provider_id, cfg=None):
    return dict((cfg or read_config())["tts"]["providers"].get(provider_id, {}))


def tts_run_cfg(provider_id, pronounce=None, cfg=None):
    """Cài đặt để đọc: của nhà cung cấp + từ điển cách đọc (tts.pronounce). pronounce: cách đọc Claude tự phân
    tích cho dự án (p["pronounce"]); từ điển người dùng tự sửa ở Cài đặt được ưu tiên hơn: người dùng ghi khoá
    viết thường ("vietlott") thì khoá của Claude ở mọi kiểu hoa/thường ("Vietlott") đều bị bỏ, không để Claude
    khớp đúng chữ hoa mà đè lên."""
    import tts
    cfg = cfg or read_config()
    user = cfg["tts"].get("lexicon") or {}
    if tts.native_english(provider_id):          # ElevenLabs tự đọc từ tiếng Anh: chỉ dùng từ điển người dùng
        return dict(tts_cfg(provider_id, cfg), lexicon=dict(user))
    low = {k.lower() for k in user if k == k.lower()}
    ai = {k: v for k, v in (pronounce or {}).items() if k not in user and k.lower() not in low}
    return dict(tts_cfg(provider_id, cfg), lexicon=dict(ai, **user))


def project_tts(p):
    """Lựa chọn giọng của dự án; dự án cũ chỉ có settings.voice (Edge)."""
    t = p["settings"].get("tts")
    if t:
        return t
    return {"provider": "edge", "voice": p["settings"].get("voice", DEFAULT_TTS["voice"]), "speed": 0.96}
