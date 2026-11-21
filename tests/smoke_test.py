"""End-to-end smoke test in mock mode. No robot or internet needed.

    python3 tests/smoke_test.py
Starts a fake AI provider + Vector Studio (--mock) and hits every feature.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "bridge"))
PORT, AI_PORT = 8799, 8798
SEEN = {}


class FakeAI(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        SEEN["system"] = body["messages"][0]["content"]
        SEEN["auth"] = self.headers.get("Authorization")
        out = json.dumps({"choices": [{"message": {"content": "**Beep** I am online."}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


def req(method, path, data=None, token=None, raw=False):
    r = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", method=method,
                               data=json.dumps(data).encode() if data is not None else None,
                               headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=20) as resp:
            b = resp.read()
            return resp.status, (b if raw else json.loads(b or b"{}"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main():
    threading.Thread(target=HTTPServer(("127.0.0.1", AI_PORT), FakeAI).serve_forever, daemon=True).start()
    data_dir = tempfile.mkdtemp()
    env = {**os.environ, "VS_DATA_DIR": data_dir, "VS_TOKEN": "test-token"}
    proc = subprocess.Popen([sys.executable, "-m", "vector_studio", "--mock", "--port", str(PORT),
                             "--host", "127.0.0.1"], cwd=ROOT, env=env)
    T = "test-token"
    passed = 0

    def check(name, cond, info=""):
        nonlocal passed
        print(("PASS " if cond else "FAIL ") + name + (f"  {info}" if not cond else ""))
        if not cond:
            proc.terminate()
            sys.exit(1)
        passed += 1

    try:
        for _ in range(50):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=1)
                break
            except Exception:
                time.sleep(0.2)

        check("rejects missing token", req("GET", "/api/status")[0] == 401)
        s, j = req("POST", "/api/connect", {"serial": None}, T)
        check("connect (pair) mock robot", s == 200 and j["status"]["connected"], j)
        s, jpg = req("GET", "/api/snapshot", token=T, raw=True)
        check("live camera frame is a JPEG", s == 200 and jpg[:2] == b"\xff\xd8")
        r = urllib.request.urlopen(f"http://127.0.0.1:{PORT}/api/stream?token={T}&fps=10", timeout=5)
        chunk = r.read(4000)
        r.close()
        check("MJPEG live stream", b"--frame" in chunk and b"\xff\xd8" in chunk)
        check("drive", req("POST", "/api/drive", {"left": 100, "right": 100}, T)[0] == 200)
        check("say", req("POST", "/api/say", {"text": "hello"}, T)[0] == 200)
        check("head + lift", req("POST", "/api/head", {"deg": 30}, T)[0] == 200 and
              req("POST", "/api/lift", {"height": 0.5}, T)[0] == 200)
        check("eye color", req("POST", "/api/eyes", {"mode": "color", "hue": 0.83, "sat": 0.7}, T)[0] == 200)
        s, png = req("GET", "/api/eyes/preview?style=matrix&hue=0.33&sat=1&token=" + T, raw=True)
        check("eye preview renders PNG", s == 200 and png[:4] == b"\x89PNG")
        s, j = req("POST", "/api/eyes", {"mode": "style", "style": "angry", "hue": 0, "sat": 1}, T)
        check("custom eye style held", s == 200 and j["status"]["custom_eyes"], j)
        s, j = req("POST", "/api/eyes", {"mode": "reset"}, T)
        check("eye reset", s == 200 and not j["status"]["custom_eyes"], j)

        s, j = req("POST", "/api/terminal", {"code": "x = 21\nx * 2"}, T)
        check("terminal runs python", j.get("output", "").strip() == "42", j)
        s, j = req("POST", "/api/terminal",
                   {"code": "robot.behavior.drive_straight(distance_mm(100), speed_mmps(50))\nvs.status()['connected']"}, T)
        check("terminal controls robot", j.get("output", "").strip() == "True", j)
        s, j = req("POST", "/api/terminal", {"code": "1/0"}, T)
        check("terminal reports errors", "ZeroDivisionError" in (j.get("error") or ""), j)
        req("POST", "/api/scripts", {"name": "spin", "code": "say('spin')"}, T)
        s, j = req("GET", "/api/scripts", token=T)
        check("save script", "spin" in j["scripts"], j)
        s, j = req("POST", "/api/scripts", {"name": "../evil", "code": "x"}, T)
        check("blocks path traversal in script names", s == 400, j)

        s, j = req("POST", "/api/settings", {"provider": "custom", "model": "fake",
                   "base_url": f"http://127.0.0.1:{AI_PORT}/v1",
                   "api_keys": {"custom": "sk-secret-123456"}}, T)
        check("save API key", s == 200 and j["api_keys"]["custom"] == "sk-s••••3456", j.get("api_keys"))
        check("key never sent back in full", "sk-secret-123456" not in json.dumps(j))
        s, j = req("POST", "/api/chat", {"message": "remember that my name is Lotus"}, T)
        check("remember command", s == 200 and "Lotus" in j["reply"], j)
        s, j = req("POST", "/api/chat", {"message": "what is my name?", "speak": True}, T)
        check("chat uses model + strips markdown", j.get("reply") == "Beep I am online.", j)
        check("memory injected into prompt", "my name is Lotus" in SEEN.get("system", ""), SEEN)
        check("API key sent to provider", SEEN.get("auth") == "Bearer sk-secret-123456", SEEN.get("auth"))

        s, j = req("POST", "/v1/chat/completions", {"model": "x", "messages": [
            {"role": "system", "content": "wirepod prompt"}, {"role": "user", "content": "hi"}]}, T)
        check("Wire-Pod OpenAI endpoint", j["choices"][0]["message"]["content"] == "Beep I am online.", j)
        r = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", method="POST",
                                   data=json.dumps({"stream": True, "messages": [{"role": "user", "content": "hi"}]}).encode(),
                                   headers={"Authorization": f"Bearer {T}", "Content-Type": "application/json"})
        sse = urllib.request.urlopen(r, timeout=10).read().decode()
        check("Wire-Pod streaming endpoint", "data: [DONE]" in sse and "online" in sse)

        s, j = req("GET", "/api/memory?q=name", token=T)
        check("memory search", any("Lotus" in m["content"] for m in j["items"]), j)

        from ghost_bridge import VectorBody
        from vector_client import Vector
        body = VectorBody(Vector(f"http://127.0.0.1:{PORT}", T))
        check("GHOST bridge: say", body.handle("vector_say", {"text": "hi from ghost"})["ok"])
        res = body.handle("vector_move", {"mm": 100, "turn_deg": 90})
        check("GHOST bridge: move", res["ok"], res)
        check("GHOST bridge: eyes", body.handle("vector_eyes", {"color": "purple", "style": "happy"})["ok"])
        res = body.handle("vector_recall", {"query": "name"})
        check("GHOST bridge: shared memory", any("Lotus" in m for m in res["memories"]), res)
        check("GHOST tool schemas", len(body.gemini_tools()[0]["functionDeclarations"]) == 7 and
              len(body.anthropic_tools()) == 7)
        s, html = req("GET", "/", raw=True)
        check("web app served", s == 200 and b"VECTOR//STUDIO" in html)
        print(f"\nAll {passed} checks passed.")
    finally:
        proc.terminate()


if __name__ == "__main__":
    main()
