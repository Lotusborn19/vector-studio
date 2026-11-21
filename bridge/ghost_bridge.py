"""GHOST -> Vector bridge.

Gives your GHOST agent a physical body. GHOST's AI (Gemini or Claude) gets a
set of "tools" it can call; this file turns those tool calls into robot actions.

Use it three ways:

1. Plug the tools into GHOST's function calling:
       from ghost_bridge import VectorBody
       body = VectorBody.from_env()
       tools = body.gemini_tools()        # or body.anthropic_tools()
       ... when the model calls a tool:
       result = body.handle(name, args)

2. Let GHOST speak through Vector:
       body.handle("vector_say", {"text": "Your phone battery is at 15%"})

3. Try it from the terminal (Termux works):
       export VECTOR_URL=http://192.168.1.50:8765
       export VECTOR_TOKEN=xxxx
       python ghost_bridge.py say "Hello from GHOST"
       python ghost_bridge.py demo
"""
from __future__ import annotations

import json
import os
import sys
import time

from vector_client import Vector, VectorError

EYE_HUES = {"green": 0.33, "vector": 0.45, "cyan": 0.55, "blue": 0.66, "purple": 0.83,
            "pink": 0.92, "red": 0.0, "orange": 0.08, "yellow": 0.15}

# One schema, converted to each provider's format below.
TOOLS = [
    {"name": "vector_say", "description": "Make the Vector robot say something out loud.",
     "params": {"text": ("string", "What Vector should say, one or two short sentences")},
     "required": ["text"]},
    {"name": "vector_move", "description": "Drive Vector. Positive mm goes forward, negative backward. "
                                           "turn_deg turns in place (positive = left).",
     "params": {"mm": ("number", "distance in millimeters, -300..300"),
                "turn_deg": ("number", "degrees to turn, -360..360")},
     "required": []},
    {"name": "vector_eyes", "description": "Change Vector's eyes. color: green, vector, cyan, blue, "
                                           "purple, pink, red, orange, yellow. style: classic, wide, happy, "
                                           "angry, sleepy, scanner, pixel, matrix, or 'normal' to reset.",
     "params": {"color": ("string", "eye color name"), "style": ("string", "eye style name")},
     "required": []},
    {"name": "vector_animate", "description": "Play a built-in Vector animation such as GreetAfterLongTime, "
                                              "FistBumpSuccess or DanceBeatGetOut.",
     "params": {"name": ("string", "animation trigger name")}, "required": ["name"]},
    {"name": "vector_status", "description": "Get Vector's connection and battery status.",
     "params": {}, "required": []},
    {"name": "vector_remember", "description": "Save a fact to the shared memory Vector and GHOST both use.",
     "params": {"fact": ("string", "the fact to remember")}, "required": ["fact"]},
    {"name": "vector_recall", "description": "Search the shared memory.",
     "params": {"query": ("string", "what to look for")}, "required": ["query"]},
]


class VectorBody:
    def __init__(self, client: Vector):
        self.v = client

    @classmethod
    def from_env(cls):
        url = os.environ.get("VECTOR_URL", "http://localhost:8765")
        token = os.environ.get("VECTOR_TOKEN", "")
        if not token:
            raise SystemExit("Set VECTOR_TOKEN (shown when Vector Studio starts).")
        return cls(Vector(url, token))

    # ---- schemas ---------------------------------------------------------
    @staticmethod
    def _json_schema(t):
        return {"type": "object",
                "properties": {k: {"type": typ, "description": d} for k, (typ, d) in t["params"].items()},
                "required": t["required"]}

    def anthropic_tools(self):
        return [{"name": t["name"], "description": t["description"],
                 "input_schema": self._json_schema(t)} for t in TOOLS]

    def openai_tools(self):
        return [{"type": "function", "function": {"name": t["name"], "description": t["description"],
                 "parameters": self._json_schema(t)}} for t in TOOLS]

    def gemini_tools(self):
        def g(t):
            s = self._json_schema(t)
            for p in s["properties"].values():
                p["type"] = p["type"].upper()
            s["type"] = "OBJECT"
            return {"name": t["name"], "description": t["description"], "parameters": s}
        return [{"functionDeclarations": [g(t) for t in TOOLS]}]

    # ---- dispatcher ------------------------------------------------------
    def handle(self, name: str, args: dict | None = None) -> dict:
        """Run one tool call. Always returns a dict (never raises) so the agent can read errors."""
        a = args or {}
        try:
            if name == "vector_say":
                self.v.say(str(a["text"]))
                return {"ok": True}
            if name == "vector_move":
                code = []
                if a.get("mm"):
                    mm = max(-300, min(300, float(a["mm"])))
                    code.append(f"robot.behavior.drive_straight(distance_mm({mm}), speed_mmps(80))")
                if a.get("turn_deg"):
                    deg = max(-360, min(360, float(a["turn_deg"])))
                    code.append(f"robot.behavior.turn_in_place(degrees({deg}))")
                if not code:
                    return {"ok": False, "error": "give mm and/or turn_deg"}
                # run as a background SDK call with behavior control
                code = ["vs.take()"] + code + ["vs.release()"]
                res = self.v.run("\n".join(code))
                return {"ok": not res.get("error"), "error": res.get("error")}
            if name == "vector_eyes":
                style = (a.get("style") or "").lower()
                hue = EYE_HUES.get((a.get("color") or "").lower())
                if style == "normal":
                    self.v.eyes_reset()
                elif style:
                    self.v.eye_style(style, hue if hue is not None else 0.45)
                elif hue is not None:
                    self.v.eye_color(hue)
                else:
                    return {"ok": False, "error": "give a color or style"}
                return {"ok": True}
            if name == "vector_animate":
                self.v.animate(str(a["name"]))
                return {"ok": True}
            if name == "vector_status":
                return {"ok": True, **self.v.status()}
            if name == "vector_remember":
                self.v.remember(str(a["fact"]))
                return {"ok": True}
            if name == "vector_recall":
                items = self.v.recall(str(a["query"])).get("items", [])
                return {"ok": True, "memories": [m["content"] for m in items]}
            return {"ok": False, "error": f"unknown tool {name}"}
        except (VectorError, KeyError, ValueError) as e:
            return {"ok": False, "error": str(e)}


def demo(body: VectorBody):
    print("status:", body.handle("vector_status"))
    for step in [("vector_eyes", {"color": "green", "style": "matrix"}),
                 ("vector_say", {"text": "GHOST is online. I have a body now."}),
                 ("vector_move", {"turn_deg": 90}),
                 ("vector_eyes", {"style": "normal"}),
                 ("vector_remember", {"fact": "GHOST connected to Vector for the first time"})]:
        print(step[0], "->", body.handle(*step))
        time.sleep(1)


if __name__ == "__main__":
    b = VectorBody.from_env()
    cmd = sys.argv[1] if len(sys.argv) > 1 else "demo"
    if cmd == "say":
        print(b.handle("vector_say", {"text": " ".join(sys.argv[2:]) or "Hello"}))
    elif cmd == "tools":
        print(json.dumps(b.gemini_tools(), indent=2))
    else:
        demo(b)
