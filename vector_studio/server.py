"""Vector Studio web server (Starlette + uvicorn).

Run:  python3 -m vector_studio            (real robot)
      python3 -m vector_studio --mock     (no robot needed)
"""
from __future__ import annotations

import argparse
import json
import secrets
import time
from pathlib import Path

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import (FileResponse, JSONResponse, Response,
                                 StreamingResponse)
from starlette.routing import Route

from . import __version__, eyes
from .brain import Brain, BrainError
from .config import DATA_DIR, ROOT, Settings, access_token
from .memory import make_memory
from .robot import (ANIMATIONS, RobotError, list_paired_robots, make_robot,
                    mock_units)
from .terminal import Terminal

STATIC = ROOT / "static"


class App:
    def __init__(self, mock: bool):
        self.settings = Settings()
        self.token = access_token()
        self.mock = mock
        self.robot = make_robot(mock)
        self.memory = make_memory(self.settings, DATA_DIR)
        self.brain = Brain(self.settings, self.memory)
        self.terminal = Terminal(self._namespace, DATA_DIR / "scripts")

    def rebuild_memory(self):
        self.memory = make_memory(self.settings, DATA_DIR)
        self.brain = Brain(self.settings, self.memory)

    def _namespace(self) -> dict:
        ns = {"vs": self.robot, "robot": getattr(self.robot, "robot", None),
              "memory": self.memory, "brain": self.brain, "eyes": eyes, "time": time,
              "say": lambda t: self.robot.say(str(t))}
        try:
            from anki_vector.util import degrees, distance_mm, speed_mmps
            ns.update(degrees=degrees, distance_mm=distance_mm, speed_mmps=speed_mmps)
        except ImportError:
            ns.update(mock_units())
        return ns


APP: App | None = None


# ---------------------------------------------------------------- helpers
def authed(request: Request) -> bool:
    auth = request.headers.get("authorization", "")
    candidates = [auth[7:]] if auth.lower().startswith("bearer ") else []
    candidates.append(request.query_params.get("token", ""))
    return any(t and secrets.compare_digest(t.encode(), APP.token.encode()) for t in candidates)


def api(handler):
    """Wrap an endpoint: token check + friendly JSON errors."""
    async def wrapped(request: Request):
        if not authed(request):
            return JSONResponse({"error": "Bad or missing access token"}, status_code=401)
        try:
            return await handler(request)
        except (RobotError, BrainError, ValueError, RuntimeError) as e:
            return JSONResponse({"error": str(e)}, status_code=400)
        except Exception as e:  # never leak a stack trace to the browser
            return JSONResponse({"error": f"{type(e).__name__}: {e}"}, status_code=500)
    return wrapped


async def body(request: Request) -> dict:
    try:
        return await request.json()
    except json.JSONDecodeError:
        return {}


def ok(**extra):
    return JSONResponse({"ok": True, **extra})


# ---------------------------------------------------------------- pages
async def index(request):
    return FileResponse(STATIC / "index.html")


async def resources(request):
    return FileResponse(STATIC / "resources.json", media_type="application/json")


async def health(request):
    return JSONResponse({"name": "vector-studio", "version": __version__, "mock": APP.mock})


# ---------------------------------------------------------------- robot
@api
async def status(request):
    return JSONResponse({**APP.robot.status(), "memory_backend": APP.memory.backend,
                         "provider": APP.settings.get("provider"),
                         "model": APP.settings.get("model")})


@api
async def robots(request):
    return JSONResponse({"paired": list_paired_robots(), "mock": APP.mock})


@api
async def connect(request):
    serial = (await body(request)).get("serial") or None
    await run_in_threadpool(APP.robot.connect, serial)
    h, s = APP.settings.get("eye_hue"), APP.settings.get("eye_saturation")
    try:
        await run_in_threadpool(APP.robot.eye_color, h, s)
    except Exception:
        pass
    return ok(status=APP.robot.status())


@api
async def disconnect(request):
    await run_in_threadpool(APP.robot.disconnect)
    return ok()


@api
async def control(request):
    hold = bool((await body(request)).get("hold"))
    APP.robot.pinned = hold
    await run_in_threadpool(APP.robot.take if hold else APP.robot.release)
    return ok(control_held=APP.robot.control_held)


@api
async def drive(request):
    b = await body(request)
    l, r = float(b.get("left", 0)), float(b.get("right", 0))
    l, r = max(-220, min(220, l)), max(-220, min(220, r))
    await run_in_threadpool(APP.robot.drive, l, r)
    return ok()


@api
async def stop(request):
    await run_in_threadpool(APP.robot.stop)
    return ok()


@api
async def head(request):
    await run_in_threadpool(APP.robot.head, float((await body(request)).get("deg", 10)))
    return ok()


@api
async def lift(request):
    await run_in_threadpool(APP.robot.lift, float((await body(request)).get("height", 0)))
    return ok()


@api
async def say(request):
    text = str((await body(request)).get("text", "")).strip()
    if not text:
        raise ValueError("Nothing to say")
    await run_in_threadpool(APP.robot.say, text)
    return ok()


@api
async def animations(request):
    return JSONResponse({"animations": ANIMATIONS})


@api
async def animate(request):
    name = str((await body(request)).get("name", ""))
    await run_in_threadpool(APP.robot.animate, name)
    return ok()


@api
async def snapshot(request):
    jpg = await run_in_threadpool(APP.robot.frame_jpeg)
    if not jpg:
        return Response(status_code=204)
    return Response(jpg, media_type="image/jpeg")


async def stream(request):
    """MJPEG live camera. Token goes in ?token= because <img> can't send headers."""
    if not authed(request):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    fps = max(1, min(15, int(request.query_params.get("fps", 8))))

    def frames():
        while APP.robot.connected:
            try:
                jpg = APP.robot.frame_jpeg()
            except Exception:
                jpg = None
            if jpg:
                yield (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: " +
                       str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
            time.sleep(1 / fps)

    return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame")


@api
async def log(request):
    return JSONResponse({"log": APP.robot.log[-80:]})


# ---------------------------------------------------------------- eyes
@api
async def eye_styles(request):
    return JSONResponse({"styles": list(eyes.STYLES)})


async def eye_preview(request):
    if not authed(request):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    q = request.query_params
    img = eyes.render(q.get("style", "classic"), float(q.get("hue", 0.45)),
                      float(q.get("sat", 1.0)))
    return Response(eyes.to_png(img), media_type="image/png",
                    headers={"Cache-Control": "no-store"})


@api
async def set_eyes(request):
    b = await body(request)
    mode = b.get("mode", "color")
    hue = float(b.get("hue", APP.settings.get("eye_hue")))
    sat = float(b.get("sat", APP.settings.get("eye_saturation")))
    if mode == "color":
        await run_in_threadpool(APP.robot.eye_color, hue, sat)
        APP.settings.update({"eye_hue": hue, "eye_saturation": sat})
    elif mode == "style":
        img = eyes.render(b.get("style", "classic"), hue, sat)
        if b.get("hold", True):
            APP.robot.hold_face(img)
        else:
            await run_in_threadpool(APP.robot.show_face, img, float(b.get("duration", 5)))
    elif mode == "reset":
        APP.robot.hold_face(None)
        if not getattr(APP.robot, "pinned", False):
            await run_in_threadpool(APP.robot.release)
    else:
        raise ValueError("mode must be color, style or reset")
    return ok(status=APP.robot.status())


@api
async def upload_face(request):
    data = await request.body()
    if not data or len(data) > 5_000_000:
        raise ValueError("Send an image under 5 MB")
    img = eyes.from_upload(data)
    APP.robot.hold_face(img)
    return ok()


# ---------------------------------------------------------------- terminal
@api
async def term_run(request):
    b = await body(request)
    res = await run_in_threadpool(APP.terminal.run, str(b.get("code", "")),
                                  str(b.get("session", "default")))
    return JSONResponse(res)


@api
async def term_reset(request):
    APP.terminal.reset(str((await body(request)).get("session", "default")))
    return ok()


@api
async def scripts(request):
    if request.method == "GET":
        name = request.query_params.get("name")
        if name:
            return JSONResponse({"name": name, "code": APP.terminal.load(name)})
        return JSONResponse({"scripts": APP.terminal.list_scripts()})
    b = await body(request)
    if request.method == "DELETE":
        APP.terminal.delete(str(b.get("name", "")))
    else:
        APP.terminal.save(str(b.get("name", "")), str(b.get("code", "")))
    return ok(scripts=APP.terminal.list_scripts())


# ---------------------------------------------------------------- AI + memory
@api
async def settings(request):
    if request.method == "POST":
        before = (APP.settings.get("memory_backend"), APP.settings.get("supabase_url"))
        APP.settings.update(await body(request))
        after = (APP.settings.get("memory_backend"), APP.settings.get("supabase_url"))
        if before != after or (await body(request)).get("supabase_key"):
            APP.rebuild_memory()
    return JSONResponse(APP.settings.public())


@api
async def ai_test(request):
    reply = await run_in_threadpool(APP.brain.test)
    return ok(reply=reply.strip())


@api
async def chat(request):
    b = await body(request)
    history = b.get("history") or []
    msg = str(b.get("message", "")).strip()
    if not msg:
        raise ValueError("Type a message")
    res = await run_in_threadpool(APP.brain.chat, history + [{"role": "user", "content": msg}])
    if b.get("speak") and APP.robot.connected:
        try:
            await run_in_threadpool(APP.robot.say, res["reply"])
        except Exception as e:
            res["speak_error"] = str(e)
    return JSONResponse(res)


@api
async def memory(request):
    if request.method == "GET":
        q = request.query_params.get("q")
        items = await run_in_threadpool(APP.memory.search if q else APP.memory.list,
                                        *( [q] if q else [200] ))
        return JSONResponse({"backend": APP.memory.backend, "items": items})
    b = await body(request)
    if request.method == "DELETE":
        await run_in_threadpool(APP.memory.delete, int(b.get("id")))
        return ok()
    content = str(b.get("content", "")).strip()
    if not content:
        raise ValueError("Memory is empty")
    item = await run_in_threadpool(APP.memory.add, content, str(b.get("kind", "fact")))
    return ok(item=item)


# ---- OpenAI-compatible endpoint for Wire-Pod's Knowledge Graph -----------
@api
async def oai_models(request):
    return JSONResponse({"object": "list", "data": [
        {"id": "vector-brain", "object": "model", "owned_by": "vector-studio"}]})


@api
async def oai_chat(request):
    b = await body(request)
    msgs = b.get("messages") or []
    # Keep Wire-Pod's own system prompt (it powers its built-in action commands)
    extra = "\n".join(m["content"] for m in msgs
                      if m.get("role") == "system" and isinstance(m.get("content"), str))
    res = await run_in_threadpool(APP.brain.chat, msgs, extra)
    created, cid = int(time.time()), "chatcmpl-" + secrets.token_hex(6)
    model = b.get("model", "vector-brain")
    if b.get("stream"):
        def sse():
            chunk = {"id": cid, "object": "chat.completion.chunk", "created": created,
                     "model": model, "choices": [{"index": 0, "delta": {
                         "role": "assistant", "content": res["reply"]}, "finish_reason": None}]}
            yield f"data: {json.dumps(chunk)}\n\n"
            chunk["choices"][0] = {"index": 0, "delta": {}, "finish_reason": "stop"}
            yield f"data: {json.dumps(chunk)}\n\n"
            yield "data: [DONE]\n\n"
        return StreamingResponse(sse(), media_type="text/event-stream")
    return JSONResponse({"id": cid, "object": "chat.completion", "created": created,
                         "model": model, "choices": [{"index": 0, "finish_reason": "stop",
                         "message": {"role": "assistant", "content": res["reply"]}}],
                         "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}})


routes = [
    Route("/", index), Route("/health", health), Route("/resources.json", resources),
    Route("/api/status", status), Route("/api/robots", robots),
    Route("/api/connect", connect, methods=["POST"]),
    Route("/api/disconnect", disconnect, methods=["POST"]),
    Route("/api/control", control, methods=["POST"]),
    Route("/api/drive", drive, methods=["POST"]), Route("/api/stop", stop, methods=["POST"]),
    Route("/api/head", head, methods=["POST"]), Route("/api/lift", lift, methods=["POST"]),
    Route("/api/say", say, methods=["POST"]),
    Route("/api/animations", animations), Route("/api/animate", animate, methods=["POST"]),
    Route("/api/snapshot", snapshot), Route("/api/stream", stream), Route("/api/log", log),
    Route("/api/eyes/styles", eye_styles), Route("/api/eyes/preview", eye_preview),
    Route("/api/eyes", set_eyes, methods=["POST"]),
    Route("/api/eyes/upload", upload_face, methods=["POST"]),
    Route("/api/terminal", term_run, methods=["POST"]),
    Route("/api/terminal/reset", term_reset, methods=["POST"]),
    Route("/api/scripts", scripts, methods=["GET", "POST", "DELETE"]),
    Route("/api/settings", settings, methods=["GET", "POST"]),
    Route("/api/ai/test", ai_test, methods=["POST"]),
    Route("/api/chat", chat, methods=["POST"]),
    Route("/api/memory", memory, methods=["GET", "POST", "DELETE"]),
    Route("/v1/models", oai_models), Route("/v1/chat/completions", oai_chat, methods=["POST"]),
]


def create_app(mock: bool = False) -> Starlette:
    global APP
    APP = App(mock)
    return Starlette(routes=routes)


def main():
    import uvicorn
    p = argparse.ArgumentParser(description="Vector Studio")
    p.add_argument("--mock", action="store_true", help="fake robot, no hardware needed")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=8765)
    a = p.parse_args()
    app = create_app(a.mock)
    print("\n  VECTOR STUDIO", __version__, "(mock robot)" if a.mock else "")
    print(f"  Open:   http://<this-device-ip>:{a.port}")
    print(f"  Token:  {APP.token}")
    print(f"  Wire-Pod Custom AI endpoint: http://<this-device-ip>:{a.port}/v1  (API key = token)\n")
    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
