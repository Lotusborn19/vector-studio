"""Settings: loaded from environment / .env, plus user-editable settings.json.

Secrets (API keys) live only on the server in settings.json (chmod 600).
The web UI only ever receives masked keys.
"""
from __future__ import annotations

import json
import os
import secrets
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("VS_DATA_DIR", ROOT / "data"))
SETTINGS_FILE = DATA_DIR / "settings.json"


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv()

# Provider presets. Every provider is reached through an OpenAI-compatible
# /chat/completions endpoint except "anthropic" and "gemini", which have
# native adapters in brain.py.
PROVIDERS = {
    "anthropic": {"label": "Claude (Anthropic)", "base_url": "https://api.anthropic.com/v1",
                  "model": "claude-haiku-5-5", "needs_key": True},
    "gemini": {"label": "Gemini (Google)", "base_url": "https://generativelanguage.googleapis.com/v1beta",
               "model": "gemini-2.5-flash", "needs_key": True},
    "openai": {"label": "OpenAI", "base_url": "https://api.openai.com/v1",
               "model": "gpt-4o-mini", "needs_key": True},
    "openrouter": {"label": "OpenRouter (any model)", "base_url": "https://openrouter.ai/api/v1",
                   "model": "meta-llama/llama-3.1-8b-instruct", "needs_key": True},
    "ollama": {"label": "Ollama (local, free)", "base_url": "http://localhost:11434/v1",
               "model": "llama3.1:8b", "needs_key": False},
    "custom": {"label": "Custom OpenAI-compatible", "base_url": "http://localhost:8000/v1",
               "model": "my-model", "needs_key": False},
}

DEFAULT_PERSONALITY = (
    "You are Vector, a small, curious, playful robot who lives on a desk. "
    "You speak every word out loud, so answer in one or two short sentences. "
    "Never use markdown, lists or emoji. Be honest; if you don't know, say so."
)

DEFAULTS = {
    "provider": "ollama",
    "model": PROVIDERS["ollama"]["model"],
    "base_url": PROVIDERS["ollama"]["base_url"],
    "api_keys": {},            # provider -> key
    "personality": DEFAULT_PERSONALITY,
    "memory_backend": "local",  # local | supabase
    "supabase_url": "",
    "supabase_key": "",
    "memory_top_k": 6,
    "eye_hue": 0.45,
    "eye_saturation": 1.0,
}

SECRET_FIELDS = ("supabase_key",)


def mask(value: str) -> str:
    if not value:
        return ""
    if len(value) <= 8:
        return "••••"
    return value[:4] + "••••" + value[-4:]


class Settings:
    """Thread-safe JSON settings store."""

    def __init__(self, path: Path = SETTINGS_FILE):
        self.path = path
        self._lock = threading.Lock()
        self._data = dict(DEFAULTS)
        if path.exists():
            try:
                self._data.update(json.loads(path.read_text()))
            except (OSError, json.JSONDecodeError):
                pass
        # env overrides for headless setups
        for prov in PROVIDERS:
            env_key = os.environ.get(f"{prov.upper()}_API_KEY")
            if env_key and not self._data["api_keys"].get(prov):
                self._data["api_keys"][prov] = env_key
        if os.environ.get("SUPABASE_URL") and not self._data["supabase_url"]:
            self._data["supabase_url"] = os.environ["SUPABASE_URL"]
            self._data["memory_backend"] = "supabase"
        if os.environ.get("SUPABASE_KEY") and not self._data["supabase_key"]:
            self._data["supabase_key"] = os.environ["SUPABASE_KEY"]

    def get(self, key, default=None):
        with self._lock:
            return self._data.get(key, default)

    def api_key(self, provider: str | None = None) -> str:
        provider = provider or self.get("provider")
        return self.get("api_keys", {}).get(provider, "")

    def update(self, patch: dict) -> None:
        with self._lock:
            keys = patch.pop("api_keys", None) or {}
            for prov, val in keys.items():
                if prov not in PROVIDERS:
                    continue
                if val is None or val == "":
                    self._data["api_keys"].pop(prov, None)   # explicit clear
                elif "••••" not in val:                       # ignore masked echo
                    self._data["api_keys"][prov] = val.strip()
            for k, v in patch.items():
                if k not in DEFAULTS or k == "api_keys":
                    continue
                if k in SECRET_FIELDS and isinstance(v, str) and "••••" in v:
                    continue
                self._data[k] = v
            self._save()

    def public(self) -> dict:
        """Settings safe to send to the browser (secrets masked)."""
        with self._lock:
            out = {k: v for k, v in self._data.items() if k != "api_keys"}
            out["api_keys"] = {p: mask(k) for p, k in self._data["api_keys"].items()}
            for f in SECRET_FIELDS:
                out[f] = mask(out.get(f, ""))
            out["providers"] = PROVIDERS
            return out

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data, indent=2))
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(self.path)


def access_token() -> str:
    """Token protecting the API + terminal. Generated once, stored in data/."""
    tok = os.environ.get("VS_TOKEN")
    if tok:
        return tok
    f = DATA_DIR / "token.txt"
    if f.exists():
        return f.read_text().strip()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tok = secrets.token_urlsafe(18)
    f.write_text(tok)
    try:
        os.chmod(f, 0o600)
    except OSError:
        pass
    return tok
