"""Vector's long-term memory.

Two backends with the same interface:
  * LocalMemory    - SQLite file in data/ (works offline, default)
  * SupabaseMemory - cloud memory through Supabase's REST API, so every
                     device (Pi, phone, GHOST) shares one brain.
Only the Python standard library is used.
"""
from __future__ import annotations

import json
import re
import sqlite3
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

STOP = set("a an the is are was were i you me my your it to of and or in on at for with "
           "what who how why when do does did can could would should be this that".split())


def keywords(text: str) -> list[str]:
    words = re.findall(r"[a-zA-Z0-9']{3,}", text.lower())
    return [w for w in dict.fromkeys(words) if w not in STOP][:8]


def score(content: str, kws: list[str]) -> int:
    low = content.lower()
    return sum(low.count(k) for k in kws)


class LocalMemory:
    backend = "local"

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        self.db.execute("""CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT DEFAULT (datetime('now')),
            kind TEXT DEFAULT 'fact',
            content TEXT NOT NULL)""")
        self.db.commit()

    def add(self, content: str, kind: str = "fact") -> dict:
        with self.lock:
            cur = self.db.execute("INSERT INTO memories (kind, content) VALUES (?, ?)",
                                  (kind, content.strip()))
            self.db.commit()
            return {"id": cur.lastrowid, "kind": kind, "content": content.strip()}

    def list(self, limit: int = 100) -> list[dict]:
        with self.lock:
            rows = self.db.execute(
                "SELECT id, created_at, kind, content FROM memories ORDER BY id DESC LIMIT ?",
                (limit,)).fetchall()
        return [dict(zip(("id", "created_at", "kind", "content"), r)) for r in rows]

    def search(self, query: str, k: int = 6) -> list[dict]:
        kws = keywords(query)
        items = self.list(500)
        facts = [m for m in items if m["kind"] == "fact"]
        ranked = sorted(items, key=lambda m: score(m["content"], kws), reverse=True)
        hits = [m for m in ranked if kws and score(m["content"], kws) > 0][:k]
        # always include the newest explicit facts so core identity isn't lost
        for m in facts[:3]:
            if m not in hits:
                hits.append(m)
        return hits[:k]

    def delete(self, mem_id: int) -> None:
        with self.lock:
            self.db.execute("DELETE FROM memories WHERE id = ?", (int(mem_id),))
            self.db.commit()


class SupabaseMemory:
    backend = "supabase"
    TABLE = "vector_memories"

    def __init__(self, url: str, key: str):
        if not url or not key:
            raise ValueError("Supabase URL and key are required")
        self.base = url.rstrip("/") + f"/rest/v1/{self.TABLE}"
        self.headers = {"apikey": key, "Authorization": f"Bearer {key}",
                        "Content-Type": "application/json"}

    def _req(self, method: str, query: str = "", body=None, prefer: str | None = None):
        h = dict(self.headers)
        if prefer:
            h["Prefer"] = prefer
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + query, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                raw = r.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"Supabase {e.code}: {e.read().decode()[:200]}") from e

    def add(self, content: str, kind: str = "fact") -> dict:
        rows = self._req("POST", "", {"kind": kind, "content": content.strip()},
                         prefer="return=representation")
        return rows[0] if rows else {}

    def list(self, limit: int = 100) -> list[dict]:
        return self._req("GET", f"?select=*&order=id.desc&limit={int(limit)}") or []

    def search(self, query: str, k: int = 6) -> list[dict]:
        kws = keywords(query)
        hits = []
        if kws:
            ors = ",".join(f"content.ilike.*{urllib.parse.quote(w)}*" for w in kws)
            rows = self._req("GET", f"?select=*&or=({ors})&order=id.desc&limit=50") or []
            hits = sorted(rows, key=lambda m: score(m["content"], kws), reverse=True)[:k]
        facts = self._req("GET", "?select=*&kind=eq.fact&order=id.desc&limit=3") or []
        for m in facts:
            if all(m["id"] != h["id"] for h in hits):
                hits.append(m)
        return hits[:k]

    def delete(self, mem_id: int) -> None:
        self._req("DELETE", f"?id=eq.{int(mem_id)}")


def make_memory(settings, data_dir: Path):
    if settings.get("memory_backend") == "supabase":
        try:
            return SupabaseMemory(settings.get("supabase_url"), settings.get("supabase_key"))
        except ValueError:
            pass
    return LocalMemory(data_dir / "memory.db")


REMEMBER = re.compile(r"^\s*(?:hey vector[, ]*)?(?:please\s+)?remember(?: that)?\s+(.+)", re.I)
FORGET = re.compile(r"^\s*(?:hey vector[, ]*)?forget (?:that )?(.+)", re.I)
