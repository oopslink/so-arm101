"""Mac-only dual-camera recording. No camera, serial or control connections."""

import base64
import io
import json
import queue
import subprocess
import threading
import time
from datetime import datetime
from fractions import Fraction
from pathlib import Path

ROOT = Path.home() / "Movies" / "SO-ARM 101"
MS = Fraction(1, 1000)
CENTERS = [2055, 2052, 2018, 1986.5, 2047.5, 1787]


def positions(values):
    return [
        round((v - c) * (100 / 1476 if i == 5 else 360 / 4095), 5)
        for i, (v, c) in enumerate(zip(values, CENTERS))
    ]


def line(file, record):
    file.write(
        json.dumps(record, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
        + "\n"
    )


class Take:
    def __init__(self, root, owner, first):
        if not first.get("images"):
            raise ValueError("等待双摄画面后再开始录像")
        self.owner = owner
        self.started = datetime.now().astimezone()
        self.path = root / self.started.strftime("%Y%m%d-%H%M%S-%f")
        self.path.mkdir(parents=True, mode=0o700)
        self.start = self.seen = time.monotonic()
        self.phase = "recording"
        self.error = ""
        self.end = None
        self.last_id = None
        self.frames = 0
        self.events = 0
        self.dropped = 0
        self.queue = queue.Queue()
        self.offer(first)
        self.worker = threading.Thread(
            target=self.encode, name="SO101-recorder", daemon=True
        )
        self.worker.start()

    def elapsed(self):
        return round(
            ((self.end if self.end is not None else time.monotonic()) - self.start)
            * 1000
        )

    def offer(self, data):
        self.seen = time.monotonic()
        if not data.get("images") or data["id"] == self.last_id:
            return
        first = self.last_id is None
        self.last_id = data["id"]
        if self.queue.qsize() >= 32:
            self.dropped += 1
            return
        # The HTTP handler may omit duplicate images in its own response.
        self.queue.put_nowait(("frame", 0 if first else self.elapsed(), data.copy()))

    def stop(self):
        if self.phase == "recording":
            self.end = time.monotonic()
            self.phase = "saving"
            self.queue.put_nowait(None)

    def encode(self):
        try:
            import av
            from PIL import Image

            partial = self.path / "dual.part.mp4"
            with (
                (self.path / "frames.jsonl").open("x", buffering=1) as frames,
                (self.path / "commands.jsonl").open("x", buffering=1) as events,
                av.open(str(partial), "w", format="mp4") as video,
            ):
                out = video.add_stream("libx264", rate=10)
                out.width, out.height = 1280, 480
                out.pix_fmt = "yuv420p"
                out.codec_context.time_base = MS
                out.time_base = MS
                out.options = {"crf": "18", "preset": "veryfast", "tune": "zerolatency"}
                last = -1
                while (item := self.queue.get()) is not None:
                    kind, t, data = item
                    if kind != "frame":
                        line(events, {"t_ms": t, "event": kind, **data})
                        self.events += 1
                        continue
                    pair = Image.new("RGB", (1280, 480))
                    for i, encoded in enumerate(data.pop("images")):
                        with Image.open(io.BytesIO(base64.b64decode(encoded))) as im:
                            if im.size != (640, 480):
                                raise ValueError("相机画面尺寸变化")
                            pair.paste(im, (640 * i, 0))
                    picture = av.VideoFrame.from_image(pair)
                    last = max(last + 1, t)
                    picture.pts = last
                    picture.time_base = MS
                    for packet in out.encode(picture):
                        video.mux(packet)
                    row = {
                        k: data.get(k)
                        for k in (
                            "id",
                            "seq",
                            "mode",
                            "age",
                            "skew",
                            "raw",
                            "goal",
                            "torque",
                            "status",
                            "load",
                        )
                    }
                    line(
                        frames,
                        dict(
                            frame=self.frames,
                            t_ms=last,
                            position=positions(data["raw"]),
                            target=positions(data["goal"]),
                            **row,
                        ),
                    )
                    self.frames += 1
                for packet in out.encode(None):
                    video.mux(packet)
            partial.rename(self.path / "dual.mp4")
            info = {
                "started": self.started.isoformat(),
                "duration_ms": self.elapsed(),
                "frames": self.frames,
                "events": self.events,
                "dropped": self.dropped,
                "layout": ["side", "wrist"],
                "size": [1280, 480],
                "axes": [
                    "shoulder_pan",
                    "shoulder_lift",
                    "elbow_flex",
                    "wrist_flex",
                    "wrist_roll",
                    "gripper",
                ],
                "units": ["deg"] * 5 + ["percent"],
                "clock": "t_ms = Mac monotonic time since recording started. Frame timestamps are video PTS. age and skew are in ms.",
                "telemetry": "raw and goal are encoder counts. position and target are calibrated. Target is retained when torque is off.",
                "commands": "Console commands sent to the controller and replies. step directions use size indices 0/1/2 (0.25/0.5/1 degrees or percentage points). move values are relative.",
            }
            (self.path / "session.json").write_text(json.dumps(info, indent=2))
            self.phase = "saved"
        except Exception as exc:  # noqa: BLE001 - isolated failure of optional encoder
            self.error = str(exc)[:180]
            self.end = time.monotonic()
            self.phase = "error"
            while not self.queue.empty():
                self.queue.get_nowait()


class Recorder:
    def __init__(self, root=ROOT):
        self.root = root
        self.take = None
        self.lock = threading.Lock()

    def state(self, client, data=None):
        with self.lock:
            take = self.take
            if not take:
                return {"phase": "idle"}
            if data is not None and take.phase == "recording" and client == take.owner:
                take.offer(data)
            return {
                "phase": take.phase,
                "mine": client == take.owner,
                "name": take.path.name,
                "elapsed": take.elapsed(),
                "frames": take.frames,
                "dropped": take.dropped,
                "error": take.error,
            }

    def request(self, client, msg, get_frame):
        op = msg.get("op")
        if op == "start":
            first = get_frame()
        with self.lock:
            take = self.take
            if op == "start":
                if take and take.phase in ("recording", "saving"):
                    raise ValueError("已有录像任务")
                self.take = Take(self.root, client, first)
            elif op == "stop" and take and msg.get("name") == take.path.name:
                take.stop()
            elif op == "show" and take:
                subprocess.Popen(["/usr/bin/open", str(take.path)])
            else:
                raise ValueError("录像状态已更新")
        return self.state(client)

    def event(self, kind, data):
        with self.lock:
            t = self.take
            if t and t.phase == "recording":
                t.queue.put_nowait((kind, t.elapsed(), data.copy()))

    def check(self):
        with self.lock:
            t = self.take
            if t and t.phase == "recording" and time.monotonic() - t.seen > 6:
                t.stop()

    def close(self):
        with self.lock:
            t = self.take
            if t:
                t.stop()
        if t:
            t.worker.join()
