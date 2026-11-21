"""Tiny Vector Studio client. Standard library only, so it runs in Termux.

    from vector_client import Vector
    v = Vector("http://192.168.1.50:8765", "YOUR_TOKEN")
    v.say("Hello from GHOST")
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request


class VectorError(RuntimeError):
    pass


class Vector:
    def __init__(self, base_url: str, token: str, timeout: float = 30):
        self.base = base_url.rstrip("/")
        self.token = token
        self.timeout = timeout

    def _req(self, method: str, path: str, data: dict | None = None):
        body = json.dumps(data).encode() if data is not None else None
        req = urllib.request.Request(
            self.base + path, data=body, method=method,
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                ctype = r.headers.get("Content-Type", "")
                raw = r.read()
                return json.loads(raw) if "json" in ctype else raw
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read()).get("error")
            except Exception:
                msg = str(e)
            raise VectorError(msg) from e
        except urllib.error.URLError as e:
            raise VectorError(f"Can't reach Vector Studio at {self.base}: {e.reason}") from e

    # robot
    def status(self): return self._req("GET", "/api/status")
    def connect(self, serial=None): return self._req("POST", "/api/connect", {"serial": serial})
    def say(self, text): return self._req("POST", "/api/say", {"text": text})
    def drive(self, left, right): return self._req("POST", "/api/drive", {"left": left, "right": right})
    def stop(self): return self._req("POST", "/api/stop", {})
    def head(self, deg): return self._req("POST", "/api/head", {"deg": deg})
    def lift(self, height): return self._req("POST", "/api/lift", {"height": height})
    def animate(self, name): return self._req("POST", "/api/animate", {"name": name})
    def snapshot(self) -> bytes: return self._req("GET", "/api/snapshot")

    # eyes
    def eye_color(self, hue, sat=1.0):
        return self._req("POST", "/api/eyes", {"mode": "color", "hue": hue, "sat": sat})

    def eye_style(self, style, hue=0.45, sat=1.0):
        return self._req("POST", "/api/eyes", {"mode": "style", "style": style, "hue": hue, "sat": sat})

    def eyes_reset(self): return self._req("POST", "/api/eyes", {"mode": "reset"})

    # brain + memory
    def chat(self, message, speak=False, history=None):
        return self._req("POST", "/api/chat", {"message": message, "speak": speak,
                                               "history": history or []})

    def remember(self, fact): return self._req("POST", "/api/memory", {"content": fact})
    def recall(self, query): return self._req("GET", "/api/memory?q=" + urllib.request.quote(query))
    def run(self, code): return self._req("POST", "/api/terminal", {"code": code, "session": "ghost"})
