"""Live Python terminal attached to the robot.

Code runs on YOUR server with full Python power, so the terminal is
protected by the access token. Never expose the server to the internet.
"""
from __future__ import annotations

import ast
import contextlib
import io
import re
import threading
import traceback
from pathlib import Path

SAFE_NAME = re.compile(r"^[A-Za-z0-9_\-]{1,48}$")


class Terminal:
    def __init__(self, namespace_factory, scripts_dir: Path, timeout: float = 30.0):
        self.namespace_factory = namespace_factory
        self.sessions: dict[str, dict] = {}
        self.scripts_dir = scripts_dir
        self.scripts_dir.mkdir(parents=True, exist_ok=True)
        self.timeout = timeout
        self._io_lock = threading.Lock()

    def _ns(self, session: str) -> dict:
        if session not in self.sessions:
            self.sessions[session] = self.namespace_factory()
        ns = self.sessions[session]
        ns.update({k: v for k, v in self.namespace_factory().items() if k in ("robot", "vs")})
        return ns

    def run(self, code: str, session: str = "default") -> dict:
        ns = self._ns(session)
        result = {"output": "", "error": None, "timed_out": False}

        def target():
            buf = io.StringIO()
            with self._io_lock, contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                try:
                    tree = ast.parse(code, mode="exec")
                    last_expr = None
                    if tree.body and isinstance(tree.body[-1], ast.Expr):
                        last_expr = ast.Expression(tree.body.pop().value)
                    exec(compile(tree, "<vector>", "exec"), ns)
                    if last_expr is not None:
                        val = eval(compile(last_expr, "<vector>", "eval"), ns)
                        if val is not None:
                            print(repr(val))
                except Exception:
                    result["error"] = traceback.format_exc(limit=3)
            result["output"] = buf.getvalue()

        t = threading.Thread(target=target, daemon=True)
        t.start()
        t.join(self.timeout)
        if t.is_alive():
            result["timed_out"] = True
            result["error"] = (f"Still running after {self.timeout:.0f}s. It keeps going "
                               "in the background; output will be lost.")
        return result

    def reset(self, session: str = "default"):
        self.sessions.pop(session, None)

    # --- saved scripts (your code library for Vector) ----------------------
    def _path(self, name: str) -> Path:
        if not SAFE_NAME.match(name):
            raise ValueError("Script names: letters, numbers, - and _ only")
        return self.scripts_dir / f"{name}.py"

    def list_scripts(self) -> list[str]:
        return sorted(p.stem for p in self.scripts_dir.glob("*.py"))

    def load(self, name: str) -> str:
        return self._path(name).read_text()

    def save(self, name: str, code: str) -> None:
        self._path(name).write_text(code)

    def delete(self, name: str) -> None:
        self._path(name).unlink(missing_ok=True)
