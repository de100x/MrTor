from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from mrtor.health import Stalls, inspect, warning


class HealthTests(TestCase):
    def test_stalls(self):
        state = Stalls()
        row = SimpleNamespace(key="a", state="downloading", seeds=0, down=0, complete=False)
        state.update([row], 1)
        state.update([row], 1900)
        self.assertEqual(state.starts, {"a": 1})
        row.state = "queued"
        state.update([row], 1901)
        self.assertFalse(state.starts)

    def test_prediction(self):
        d = dict(predicted=None, state="Healthy", wear=None, read=None, write=None)
        self.assertFalse(warning(d))
        for key in ("predicted", "read", "write", "wear"):
            self.assertTrue(warning(dict(d, **{key: True if key == "predicted" else 100})))

    @patch("mrtor.health.smart", return_value=[])
    def test_storage(self, probe):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            for name, data in (("x/a", b"one"), ("y/a", b"two"), ("z", b"one")):
                path = root / name
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(data)
            row = SimpleNamespace(name="demo", state="downloading", complete=False,
                                  source_change=(), error="", findings=())
            files = [(i, name, 3, 3, 1) for i, name in enumerate(("x/a", "y/a", "z", "missing"))]
            files.append((4, "new", 200, 0, 1))
            snap = ([str(root)], [(row, str(root), files, 1800)])
            quick = inspect(snap, Event())
            self.assertEqual(quick.duplicates[0][1], [root/"x/a", root/"y/a"])
            self.assertEqual(next(iter(quick.volumes.values())).required, 200)
            self.assertEqual([x[0] for x in quick.issues[0][1]], ["stalled", "missing"])
            self.assertEqual(inspect(snap, Event(), True).duplicates[0][1], [root/"x/a", root/"z"])
