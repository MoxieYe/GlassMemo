"""稳定性用例：数据损坏、写入失败、备份轮转。

只依赖标准库 unittest，直接运行：

    .venv/bin/python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

# constants 在导入时读取 GLASSMEMO_DATA_DIR，必须先设环境再导入项目模块
_TMP = tempfile.TemporaryDirectory(prefix="glassmemo-test-")
os.environ["GLASSMEMO_DATA_DIR"] = _TMP.name

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from glassmemo.config import atomic_write_json, read_json  # noqa: E402
from glassmemo.storage import Event, Note, NoteStore  # noqa: E402

# QTimer（NoteStore 的延迟保存）需要事件调度器，否则会有 startTimer 警告
from PySide6.QtCore import QCoreApplication  # noqa: E402

_APP = QCoreApplication.instance() or QCoreApplication([])


class AtomicWriteTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = Path(_TMP.name)

    def test_roundtrip(self) -> None:
        path = self.dir / "roundtrip.json"
        self.assertTrue(atomic_write_json(path, {"a": 1, "中文": "值"}))
        self.assertEqual(path.read_text(encoding="utf-8").count("中文"), 1)
        self.assertEqual(read_json(path), {"a": 1, "中文": "值"})

    def test_backup_rotation(self) -> None:
        path = self.dir / "rotate.json"
        atomic_write_json(path, {"n": 1}, backups=2)
        atomic_write_json(path, {"n": 2}, backups=2)
        atomic_write_json(path, {"n": 3}, backups=2)

        self.assertEqual(read_json(path), {"n": 3})
        self.assertEqual(read_json(self.dir / "rotate.json.bak.1"), {"n": 2})
        self.assertEqual(read_json(self.dir / "rotate.json.bak.2"), {"n": 1})

    def test_write_failure_is_reported(self) -> None:
        # 目标父路径被一个普通文件占用，mkdir 会失败
        blocker = self.dir / "blocked"
        blocker.write_text("x", encoding="utf-8")
        self.assertFalse(atomic_write_json(blocker / "child.json", {"a": 1}))

    def test_corrupt_file_is_backed_up(self) -> None:
        path = self.dir / "broken.json"
        path.write_text("{ not json", encoding="utf-8")
        self.assertIsNone(read_json(path))
        backups = list(self.dir.glob("broken.json.bak.*.corrupt"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(encoding="utf-8"), "{ not json")

    def test_non_object_json_is_rejected(self) -> None:
        path = self.dir / "list.json"
        path.write_text(json.dumps([1, 2, 3]), encoding="utf-8")
        self.assertIsNone(read_json(path))

    def test_recovers_from_rolling_backup(self) -> None:
        path = self.dir / "recover.json"
        path.write_text(json.dumps({"ok": True}), encoding="utf-8")
        atomic_write_json(path, {"ok": False}, backups=3)  # 旧文件转成 .bak.1
        path.write_text("{ broken", encoding="utf-8")

        self.assertEqual(read_json(path), {"ok": True})
        # 主文件被就地修复，后续保存不会把损坏内容转进备份
        self.assertEqual(read_json(path), {"ok": True})


class ModelToleranceTests(unittest.TestCase):
    def test_note_from_dict_survives_garbage(self) -> None:
        note = Note.from_dict(
            {
                "id": "",
                "title": None,
                "text": None,
                "x": "not-a-number",
                "y": None,
                "width": 999999,
                "height": -10,
                "opacity": "bad",
                "created": "not-a-date",
                "reminders": ["bad", {"id": "e1", "at": "nope", "lead_minutes": "x"}],
            }
        )
        self.assertTrue(note.id)
        self.assertEqual(note.text, "")
        self.assertEqual(note.x, 80)
        self.assertEqual(note.width, 900)
        self.assertGreaterEqual(note.height, 140)
        self.assertIsNone(note.opacity)
        self.assertEqual(len(note.reminders), 1)
        self.assertIsNotNone(note.created)
        self.assertIsNotNone(note.reminders[0].at)

    def test_event_from_dict_survives_garbage(self) -> None:
        event = Event.from_dict({"at": None, "lead_minutes": -99, "repeat": None})
        self.assertIsNotNone(event.at)
        self.assertEqual(event.lead_minutes, 0)
        self.assertEqual(event.repeat, "none")


class StoreRecoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = Path(_TMP.name)
        self.path = self.dir / "notes-recovery.json"

    def test_corrupt_store_does_not_raise(self) -> None:
        self.path.write_text("{{{ broken", encoding="utf-8")
        store = NoteStore(self.path)
        store.flush()
        self.assertEqual(store.notes, {})
        self.assertTrue(list(self.dir.glob("notes-recovery.json.bak.*.corrupt")))

    def test_partial_data_keeps_good_entries(self) -> None:
        payload = {
            "version": 1,
            "notes": [
                {"id": "good", "title": "好便签", "text": "内容", "x": 10, "y": 10},
                "垃圾数据",
                {"id": "good2", "title": "另一条"},
            ],
            "events": [{"id": "ev", "title": "日程", "at": "2026-01-01T09:00:00"}],
        }
        self.path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        store = NoteStore(self.path)
        self.assertEqual(set(store.notes), {"good", "good2"})
        self.assertIn("ev", store.events)
        store.flush()

    def test_flush_creates_backups(self) -> None:
        store = NoteStore(self.path)
        store.create_note(Note(id="n1", title="一"))
        store.flush()
        store.create_note(Note(id="n2", title="二"))
        store.flush()
        self.assertTrue((self.dir / "notes-recovery.json.bak.1").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
