"""Robot connection layer.

RealRobot wraps the Vector Python SDK (wirepod_vector_sdk / anki_vector).
MockRobot fakes a robot so you can build and test the app with no hardware:
start the server with  --mock.
"""
from __future__ import annotations

import configparser
import io
import math
import threading
import time
from pathlib import Path

from PIL import Image, ImageDraw

from . import eyes

SDK_CONFIG = Path.home() / ".anki_vector" / "sdk_config.ini"

# A few safe animation triggers that exist on stock firmware.
ANIMATIONS = [
    "GreetAfterLongTime", "FistBumpSuccess", "PounceSuccess", "ComeHereSuccess",
    "BlackJack_Victor_Win", "DanceBeatGetOut", "KnowledgeGraphSuccess", "Feedback_GoodRobot",
]


def list_paired_robots() -> list[dict]:
    """Robots already paired with the SDK (written by `python3 -m anki_vector.configure`)."""
    if not SDK_CONFIG.exists():
        return []
    cp = configparser.ConfigParser()
    cp.read(SDK_CONFIG)
    return [
        {"serial": s, "name": cp[s].get("name", ""), "ip": cp[s].get("ip", "")}
        for s in cp.sections()
    ]


class RobotError(RuntimeError):
    pass


class BaseRobot:
    mock = False

    def __init__(self):
        self.lock = threading.RLock()
        self.serial = None
        self.name = None
        self.connected = False
        self.control_held = False
        self.log: list[str] = []
        self._eye_thread = None
        self._eye_image = None
        self._release_timer = None

    def _note(self, msg: str):
        self.log.append(f"{time.strftime('%H:%M:%S')} {msg}")
        del self.log[:-200]

    # Custom eyes are only shown for a few seconds per call, so we keep
    # re-sending them in a background loop while "hold eyes" is on.
    def hold_face(self, img: Image.Image | None):
        self._eye_image = img
        if img is None:
            return
        if self._eye_thread and self._eye_thread.is_alive():
            return

        def loop():
            while self._eye_image is not None and self.connected:
                try:
                    self.show_face(self._eye_image, 5.0)
                except Exception as e:  # keep the loop alive
                    self._note(f"face loop error: {e}")
                time.sleep(4.5)

        self._eye_thread = threading.Thread(target=loop, daemon=True)
        self._eye_thread.start()

    def status(self) -> dict:
        return {
            "connected": self.connected, "serial": self.serial, "name": self.name,
            "mock": self.mock, "control_held": self.control_held,
            "custom_eyes": self._eye_image is not None,
            "battery": self.battery() if self.connected else None,
        }


class RealRobot(BaseRobot):
    def __init__(self):
        super().__init__()
        self.robot = None
        try:
            import anki_vector  # noqa: F401
        except ImportError as e:
            raise RobotError(
                "Vector SDK not installed. Run: pip install wirepod_vector_sdk") from e

    def connect(self, serial: str | None = None):
        import anki_vector
        with self.lock:
            if self.connected:
                self.disconnect()
            # behavior_control_level=None: Vector keeps his personality;
            # we only take control while a command runs.
            self.robot = anki_vector.Robot(serial=serial, behavior_control_level=None,
                                           cache_animation_lists=False)
            self.robot.connect()
            self.serial = serial or getattr(self.robot.conn, "name", None)
            self.name = getattr(self.robot.conn, "name", serial)
            self.connected = True
            try:
                self.robot.camera.init_camera_feed()
            except Exception as e:
                self._note(f"camera feed not started: {e}")
            self._note(f"connected to {self.name}")

    def disconnect(self):
        with self.lock:
            self._eye_image = None
            if self.robot:
                try:
                    if self.control_held:
                        self.release()
                    self.robot.disconnect()
                except Exception:
                    pass
            self.robot = None
            self.connected = False
            self.control_held = False

    def _need(self):
        if not self.connected or not self.robot:
            raise RobotError("Not connected to Vector")

    # --- behavior control -------------------------------------------------
    def take(self):
        self._need()
        if not self.control_held:
            self.robot.conn.request_control(timeout=10.0)
            self.control_held = True
            self._note("took behavior control")

    def release(self):
        if self.robot and self.control_held:
            try:
                self.robot.conn.release_control(timeout=10.0)
            finally:
                self.control_held = False
                self._note("released behavior control")

    def _temp_control(self, seconds=4.0):
        """Take control now, give it back after `seconds` of no commands."""
        self.take()
        if self._release_timer:
            self._release_timer.cancel()
        if self._eye_image is None and not getattr(self, "pinned", False):
            self._release_timer = threading.Timer(seconds, self.release)
            self._release_timer.daemon = True
            self._release_timer.start()

    # --- sensors ----------------------------------------------------------
    def frame_jpeg(self) -> bytes | None:
        self._need()
        img = self.robot.camera.latest_image
        if img is None:
            return None
        buf = io.BytesIO()
        img.raw_image.convert("RGB").save(buf, "JPEG", quality=70)
        return buf.getvalue()

    def battery(self):
        try:
            b = self.robot.get_battery_state()
            return {"volts": round(b.battery_volts, 2), "level": int(b.battery_level),
                    "charging": bool(b.is_charging)}
        except Exception:
            return None

    # --- actions ----------------------------------------------------------
    def drive(self, left: float, right: float):
        with self.lock:
            self._temp_control(2.0)
            self.robot.motors.set_wheel_motors(left, right)

    def stop(self):
        with self.lock:
            self._need()
            self.robot.motors.stop_all_motors()

    def head(self, deg: float):
        from anki_vector.util import degrees
        with self.lock:
            self._temp_control()
            self.robot.behavior.set_head_angle(degrees(max(-22, min(45, deg))))

    def lift(self, height: float):
        with self.lock:
            self._temp_control()
            self.robot.behavior.set_lift_height(max(0.0, min(1.0, height)))

    def say(self, text: str):
        with self.lock:
            self._temp_control(8.0)
            self.robot.behavior.say_text(text[:300])

    def animate(self, trigger: str):
        with self.lock:
            self._temp_control(8.0)
            self.robot.anim.play_animation_trigger(trigger)

    def eye_color(self, hue: float, sat: float):
        with self.lock:
            self._temp_control()
            self.robot.behavior.set_eye_color(hue=hue, saturation=sat)

    def show_face(self, img: Image.Image, duration: float = 5.0):
        from anki_vector.screen import convert_image_to_screen_data
        with self.lock:
            self.take()
            data = convert_image_to_screen_data(img.resize((eyes.SCREEN_W, eyes.SCREEN_H)))
            self.robot.screen.set_screen_with_image_data(data, duration, interrupt_running=True)


class MockRobot(BaseRobot):
    """Pretend robot for development: fake camera, logs every command."""
    mock = True

    def __init__(self):
        super().__init__()
        self.state = {"x": 0.0, "y": 0.0, "angle": 0.0, "head": 10.0, "lift": 0.0,
                      "left": 0.0, "right": 0.0, "hue": 0.45, "sat": 1.0, "said": ""}
        self.face = None
        self._last = time.time()
        self.robot = self  # terminal code uses robot.behavior.* like the real SDK
        self.behavior = _MockBehavior(self)
        self.motors = self

    def connect(self, serial=None):
        self.serial = serial or "00e20100"
        self.name = "Vector-M0CK"
        self.connected = True
        self._note(f"[mock] connected to {self.name}")

    def disconnect(self):
        self._eye_image = None
        self.connected = False
        self.control_held = False

    def take(self):
        self.control_held = True

    def release(self):
        self.control_held = False

    def battery(self):
        return {"volts": 3.95, "level": 2, "charging": False}

    def _physics(self):
        now = time.time()
        dt, self._last = now - self._last, now
        s = self.state
        v = (s["left"] + s["right"]) / 2
        s["angle"] += (s["right"] - s["left"]) / 48.0 * dt
        s["x"] += v * math.cos(s["angle"]) * dt
        s["y"] += v * math.sin(s["angle"]) * dt

    def frame_jpeg(self):
        self._physics()
        s = self.state
        img = Image.new("RGB", (640, 360), (4, 12, 6))
        d = ImageDraw.Draw(img)
        shift = int(s["angle"] * 120) % 40
        horizon = 180 + int((s["head"] - 10) * 3)
        for x in range(-40, 680, 40):
            d.line((x + shift, horizon, x * 2 - 320 + shift * 2, 360), fill=(0, 90, 30))
        for i in range(8):
            y = horizon + int((i + (s["x"] / 30) % 1) ** 2 * 3)
            d.line((0, y, 640, y), fill=(0, 70, 25))
        d.rectangle((0, 0, 640, horizon), fill=(0, 6, 3))
        d.text((12, 10), "VECTOR STUDIO // MOCK CAMERA", fill=(0, 255, 120))
        d.text((12, 28), time.strftime("%H:%M:%S"), fill=(0, 200, 90))
        d.text((12, 330), f"pos {s['x']:.0f},{s['y']:.0f}mm  head {s['head']:.0f}deg  "
                          f"lift {s['lift']:.1f}", fill=(0, 200, 90))
        if s["said"]:
            d.text((12, 300), f'says: "{s["said"][:60]}"', fill=(180, 255, 200))
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=70)
        return buf.getvalue()

    def drive(self, left, right):
        self._physics()
        self.state.update(left=float(left), right=float(right))

    def stop(self):
        self.state.update(left=0.0, right=0.0)

    set_wheel_motors = drive      # robot.motors.* compatibility
    stop_all_motors = stop

    def head(self, deg):
        self.state["head"] = max(-22, min(45, float(deg)))

    def lift(self, height):
        self.state["lift"] = max(0.0, min(1.0, float(height)))

    def say(self, text):
        self.state["said"] = text
        self._note(f"[mock] say: {text}")

    def animate(self, trigger):
        self._note(f"[mock] animation: {trigger}")

    def eye_color(self, hue, sat):
        self.state.update(hue=hue, sat=sat)

    def show_face(self, img, duration=5.0):
        self.face = img


def _num(v):
    """Accept plain numbers or SDK unit objects (degrees(), distance_mm())."""
    for attr in ("degrees", "distance_mm", "speed_mmps"):
        if hasattr(v, attr):
            return float(getattr(v, attr))
    return float(v)


class _MockBehavior:
    """Same method names as anki_vector's robot.behavior, so scripts port 1:1."""

    def __init__(self, bot: "MockRobot"):
        self.bot = bot

    def drive_straight(self, distance, speed=None, **kw):
        s = self.bot.state
        d = _num(distance)
        s["x"] += d * math.cos(s["angle"])
        s["y"] += d * math.sin(s["angle"])
        self.bot._note(f"[mock] drive_straight {d:.0f}mm")

    def turn_in_place(self, angle, **kw):
        self.bot.state["angle"] += math.radians(_num(angle))
        self.bot._note(f"[mock] turn_in_place {_num(angle):.0f}deg")

    def say_text(self, text, **kw):
        self.bot.say(text)

    def set_head_angle(self, angle, **kw):
        self.bot.head(_num(angle))

    def set_lift_height(self, height, **kw):
        self.bot.lift(height)

    def set_eye_color(self, hue, saturation):
        self.bot.eye_color(hue, saturation)

    def drive_off_charger(self):
        self.bot._note("[mock] drive_off_charger")

    def drive_on_charger(self):
        self.bot._note("[mock] drive_on_charger")


class _Unit:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def mock_units() -> dict:
    """Stand-ins for anki_vector.util helpers when the SDK isn't installed."""
    return {"degrees": lambda v: _Unit(degrees=float(v)),
            "distance_mm": lambda v: _Unit(distance_mm=float(v)),
            "speed_mmps": lambda v: _Unit(speed_mmps=float(v))}


def make_robot(mock: bool) -> BaseRobot:
    return MockRobot() if mock else RealRobot()
