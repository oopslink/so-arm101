"""Recording tests using generated colors and synthetic encoder samples only."""

import base64
import io
import json
import tempfile
import unittest
from pathlib import Path

import av
from arm_recording import Recorder
from PIL import Image


def jpeg(color):
    buf = io.BytesIO()
    Image.new("RGB", (640, 480), color=color).save(buf, format="JPEG")
    return base64.b64encode(buf.getvalue()).decode()


class RecordTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.rec = Recorder(Path(tmp.name))
        self.addCleanup(self.rec.close)
        self.data = {
            "id": 1,
            "images": [jpeg("red"), jpeg("blue")],
            "raw": [2055, 2052, 2018, 1986, 2047, 1787],
            "goal": [2055, 2052, 2018, 1986, 2047, 3263],
        }

    def start(self):
        return self.rec.request("one", {"op": "start"}, lambda: self.data)

    def test_video_and_data(self):
        session = self.start()
        with self.assertRaises(ValueError):
            self.start()
        self.rec.state("one", self.data)
        self.rec.state("other", {**self.data, "id": 2})
        self.rec.event("command", {"op": "step", "serial": 1})
        self.rec.state("one", {**self.data, "id": 3})
        self.rec.request("one", {"op": "stop", "name": session["name"]}, None)
        self.rec.close()
        take = self.rec.take
        self.assertEqual(take.phase, "saved", take.error)
        rows = [
            json.loads(x) for x in (take.path / "frames.jsonl").read_text().splitlines()
        ]
        self.assertEqual([r["id"] for r in rows], [1, 3])
        self.assertEqual(rows[0]["position"][-1], 0)
        self.assertEqual(rows[0]["target"][-1], 100)
        self.assertEqual(
            json.loads((take.path / "commands.jsonl").read_text())["op"], "step"
        )
        with av.open(str(take.path / "dual.mp4")) as file:
            frames = list(file.decode(video=0))
            self.assertEqual(
                [round(f.time * 1000) for f in frames], [r["t_ms"] for r in rows]
            )
            img = frames[0].to_image()
            self.assertEqual(img.size, (1280, 480))
            self.assertGreater(img.getpixel((100, 100))[0], 230)
            self.assertGreater(img.getpixel((800, 100))[2], 230)

    def test_disconnect_finalizes(self):
        self.start()
        self.rec.take.seen -= 10
        self.rec.check()
        self.rec.close()
        self.assertEqual(self.rec.take.phase, "saved")
        self.assertEqual(self.rec.take.frames, 1)
        self.assertEqual(self.rec.take.events, 0)

    def test_offline(self):
        with self.assertRaises(ValueError):
            self.rec.request("one", {"op": "start"}, lambda: {"wait": "offline"})
        self.assertIsNone(self.rec.take)


if __name__ == "__main__":
    unittest.main()
