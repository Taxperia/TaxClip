"""Pano koruması, ayar kurtarma, kilit, favori sırası, çizim ve replay regresyonları."""
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QDateTime, QMimeData, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import QApplication

from clipstack.app import TrayApp
from clipstack.clipboard_watcher import ClipboardWatcher
from clipstack.sensitive_detector import SensitiveDataDetector
from clipstack.settings import Settings
from clipstack.storage import ClipItemType, Storage
from clipstack.ui.drawing_widget import DrawingCanvas, _png_bytes
from clipstack.updater import _validate_download_url, check_for_updates
from clipstack.utils_crypto import encrypt_aes256
from clipstack.video_recorder import AdvancedVideoRecorder

APP = QApplication.instance() or QApplication([])
MOD = "clipstack.clipboard_watcher."


class _Clipboard:
    def __init__(self, md):
        self.md, self.cleared = md, False
        self.dataChanged = SimpleNamespace(connect=lambda _cb: None)

    def mimeData(self):
        return self.md

    def image(self):
        return QImage()

    def text(self):
        return self.md.text()

    def clear(self):
        self.cleared = True


class _Store:
    def __init__(self):
        self.added = []

    def add_item(self, *args, **kwargs):
        self.added.append(args[1])
        return {"id": 1}


class ClipboardProtectionTests(unittest.TestCase):
    def _capture(self, text, foreground="chrome.exe", owner="chrome.exe", fmt=None, value=b"\x01", **settings):
        md = QMimeData()
        md.setText(text)
        if fmt:
            md.setData(f'application/x-qt-windows-mime;value="{fmt}"', value)
        settings.setdefault("block_sensitive_data", False)
        clipboard, store = _Clipboard(md), _Store()
        with patch(MOD + "get_foreground_process_name", return_value=foreground), \
                patch(MOD + "get_clipboard_owner_process_name", return_value=owner), \
                patch(MOD + "clipboard_has_ignore_format", return_value=False):
            watcher = ClipboardWatcher(clipboard, store, settings)
            watcher._poll_timer.stop()
            watcher._on_clip_changed()
        return watcher, clipboard, store

    def test_password_manager_behind_another_window_is_skipped(self):
        self.assertEqual(self._capture("s3cret", owner="keepass.exe")[2].added, [])
        self.assertEqual(self._capture("merhaba")[2].added, ["merhaba"])
        self.assertEqual(self._capture("merhaba", owner=None)[2].added, ["merhaba"])

    def test_private_clipboard_formats_are_honoured(self):
        for fmt, value, stored in (
            ("ExcludeClipboardContentFromMonitorProcessing", b"\x01", False),
            ("Clipboard Viewer Ignore", b"\x01", False),
            ("CanIncludeInClipboardHistory", b"\x00\x00\x00\x00", False),
            ("CanIncludeInClipboardHistory", b"\x01\x00\x00\x00", True),
        ):
            with self.subTest(fmt=fmt, value=value):
                self.assertEqual(bool(self._capture("metin", fmt=fmt, value=value)[2].added), stored)

    def test_auto_clear_works_for_masked_and_blocked_text(self):
        for blocked in (False, True):
            for text in ("  password: hunter2\n", "4111 1111 1111 1111"):
                with self.subTest(blocked=blocked, text=text):
                    watcher, clipboard, _ = self._capture(
                        text, block_sensitive_data=blocked, auto_clear_clipboard_seconds=15)
                    self.assertIsNotNone(watcher._clear_timer)
                    watcher._clear_timer.timeout.emit()
                    self.assertTrue(clipboard.cleared)

    def test_auto_clear_leaves_newer_content(self):
        watcher, clipboard, _ = self._capture("password: a", auto_clear_clipboard_seconds=15)
        clipboard.md = QMimeData()
        clipboard.md.setText("yeni içerik")
        watcher._clear_timer.timeout.emit()
        self.assertFalse(clipboard.cleared)


class DetectorTests(unittest.TestCase):
    def test_whole_secret_is_masked(self):
        github = "ghp_" + "a1" * 18
        for text, secret in (
            ("TR33 0006 1005 1978 6457 8413 26", "0006 1005"),
            ("password: iki kelime var", "kelime"),
            (f"anahtar {github} burada", github),
            ("AKIA" + "IOSFODNN7EXAMPLE", "IOSFODNN7EXAMPLE"),
            ("-----BEGIN PRIVATE KEY-----\nMIIgizli\n-----END PRIVATE KEY-----", "MIIgizli"),
        ):
            with self.subTest(text=text):
                masked, changed = SensitiveDataDetector({}).mask_text(text)
                self.assertTrue(changed)
                self.assertNotIn(secret, masked)

    def test_neighbouring_fields_and_plain_text_survive(self):
        detector = SensitiveDataDetector({})
        self.assertIn("user: ali", detector.mask_text("password: x y, user: ali")[0])
        self.assertEqual(detector.mask_text("Compass: north")[1], False)


class UpdaterTests(unittest.TestCase):
    def test_exe_checksum_is_chosen_over_other_packages(self):
        base = "https://github.com/taxperia/taxclip/releases/download/v99/"
        names = ("A-setup.exe", "A-setup.exe.sha256", "A.zip", "A.zip.sha256")
        response = SimpleNamespace(
            url="https://api.github.com/x", raise_for_status=lambda: None,
            json=lambda: {"tag_name": "v99.0.0", "body": "0" * 64 + "  A.zip",
                          "assets": [{"name": n, "browser_download_url": base + n} for n in names]},
        )
        with patch("clipstack.updater.requests.get", return_value=response):
            info = check_for_updates("taxperia", "taxclip", "1.0.0")
        self.assertEqual(info["sha256_url"], base + "A-setup.exe.sha256")
        self.assertIsNone(info["sha256_expected"])
        _validate_download_url("https://release-assets.githubusercontent.com/x/A-setup.exe")


class SettingsRecoveryTests(unittest.TestCase):
    def test_corrupt_file_falls_back_to_backup_then_reports_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            settings = Settings(path)
            settings.set("encrypt_data", True)
            settings.save()
            path.write_text("{bozuk", "utf-8")
            restored = Settings(path)
            restored.load()
            self.assertTrue(restored.get("encrypt_data"))
            self.assertFalse(restored.load_failed)

            path.write_text("", "utf-8")
            path.with_suffix(".json.bak").write_text("", "utf-8")
            lost = Settings(path)
            lost.load()
            self.assertTrue(lost.load_failed)
            self.assertTrue(path.with_suffix(".json.corrupt").exists())


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.settings = {"block_sensitive_data": False}
        self.db = Storage(Path(self.tmp.name) / "t.db", self.settings)

    def tearDown(self):
        self.db.conn.close()
        self.tmp.cleanup()

    def _add(self, text, day):
        return self.db.add_item(ClipItemType.TEXT, text, None, None, f"2026-01-{day:02} 10:00:00")["id"]

    def test_latest_favourite_comes_first_even_if_copied_earlier(self):
        old, mid, new = (self._add(t, d) for t, d in (("eski", 1), ("orta", 2), ("yeni", 3)))
        self.db.set_favorite(new, True)
        # Sütun eklenmeden önce favorilenmiş kayıt
        self.db.conn.execute("UPDATE clip_items SET favorited_at = NULL WHERE id = ?", (new,))
        self.db.set_favorite(old, True)
        self.assertEqual([r["id"] for r in self.db.list_items(favorites_only=True)], [old, new])
        self.db.conn.execute("UPDATE clip_items SET favorited_at = '2026-02-01 00:00:00.000' WHERE id = ?", (old,))
        self.db.set_pinned(mid, True)
        self.db.set_pinned(old, True)  # zaten favori: sırası değişmez
        self.assertEqual([r["id"] for r in self.db.list_items(favorites_only=True)][0], mid)

    def test_card_metadata_is_encrypted_and_readable(self):
        item = self._add("metin", 1)
        self.db.update_item_meta(item, custom_title="Eski açık ad")
        self.settings.update(encrypt_data=True, encryption_key="parola")
        self.db.encrypt_plain_metadata()
        self.db.update_item_meta(item, tags="banka", collection="Kodlar")
        raw = tuple(self.db.conn.execute("SELECT custom_title, tags, collection FROM clip_items").fetchone())
        for value, plain in zip(raw, ("Eski açık ad", "banka", "Kodlar")):
            self.assertNotIn(plain, value)
        row = self.db.get_item(item)
        self.assertEqual((row["custom_title"], row["tags"]), ("Eski açık ad", "banka"))
        self.assertEqual(self.db.list_collections(), ["Kodlar"])

    def test_nothing_is_stored_in_plain_text_without_a_key(self):
        self.settings.update(encrypt_data=True)
        self.assertIsNone(self.db.add_item(ClipItemType.TEXT, "gizli", None, None, "2026-01-01 10:00:00"))

    def test_encrypted_database_is_recognised(self):
        self._add("düz metin " * 20, 1)
        self.db.add_drawing("iVBORw0KGgo" + "A" * 80, "çizim")
        self.assertFalse(self.db.has_encrypted_data())
        self.db.conn.execute("UPDATE clip_items SET text_content = ?", (encrypt_aes256("gizli metin", "p"),))
        self.assertTrue(self.db.has_encrypted_data())


class IdleLockTests(unittest.TestCase):
    def _app(self, minutes_idle, can_unlock=True, timeout=5):
        window = SimpleNamespace(isVisible=lambda: True, hide=lambda: setattr(app, "hidden", True))
        app = SimpleNamespace(
            settings={"biometric_lock_timeout": timeout}, is_locked=False, hidden=False, window=window,
            _compact_panel=None, _settings_dialog=None, tray=None, _totp_prompt_open=False,
            app=SimpleNamespace(activeWindow=lambda: None, activeModalWidget=lambda: None),
            _last_activity=QDateTime.currentDateTime().addSecs(-60 * minutes_idle),
            _can_unlock=lambda: can_unlock,
        )
        app._idle_expired = lambda: TrayApp._idle_expired(app)
        app._hide_locked_windows = lambda: TrayApp._hide_locked_windows(app)
        with patch("clipstack.app.notify_tray"):
            TrayApp._check_idle_lock(app)
        return app

    def test_locks_only_after_timeout_and_when_unlock_is_possible(self):
        locked = self._app(6)
        self.assertTrue(locked.is_locked and locked.hidden)
        self.assertFalse(self._app(4).is_locked)
        self.assertFalse(self._app(60, can_unlock=False).is_locked)
        self.assertFalse(self._app(60, timeout=0).is_locked)


class DrawingTests(unittest.TestCase):
    @staticmethod
    def _stroke(y):
        # Hızlı çizim: noktalar birbirinden uzak
        return {"tool": "pen", "points": [(50.0, y), (400.0, y)], "color": "#ff0000", "size": 3}

    def test_stroke_erase_works_between_points_and_after_reload(self):
        canvas = DrawingCanvas()
        for y in (100.0, 200.0):
            canvas._commit(canvas._base, canvas._items + (self._stroke(y),))
        reopened = DrawingCanvas()
        reopened.load_from_bytes(canvas.get_image_bytes())
        self.assertTrue(reopened._erase_stroke_at((225, 104)))
        self.assertEqual([i["points"][0][1] for i in reopened._items], [200.0])
        self.assertFalse(reopened._erase_stroke_at((225, 150)))
        reopened.undo()
        self.assertEqual(len(reopened._items), 2)

    def test_stroke_erase_works_on_old_flat_images(self):
        image = QImage(800, 600, QImage.Format_RGB32)
        image.fill(Qt.white)
        painter = QPainter(image)
        painter.setPen(QPen(QColor("red"), 5))
        painter.drawLine(100, 100, 300, 200)
        painter.drawLine(500, 100, 500, 300)
        painter.end()
        canvas = DrawingCanvas()
        canvas.load_from_bytes(_png_bytes(image))
        self.assertTrue(canvas._erase_stroke_at((200, 152)))
        self.assertEqual(QColor(canvas._base.pixel(200, 150)), QColor(Qt.white))
        self.assertEqual(QColor(canvas._base.pixel(500, 200)), QColor("red"))


class ReplaySnapshotTests(unittest.TestCase):
    def test_live_segment_is_cut_before_the_unfinished_frame(self):
        def packet(pid, start):
            return bytes([0x47, (0x40 if start else 0) | pid >> 8, pid & 0xFF]) + bytes(185)

        whole = packet(0x100, True) + packet(0x100, False) + packet(0x101, True)
        with tempfile.TemporaryDirectory() as tmp:
            segment = Path(tmp) / "replay_000.ts"
            segment.write_bytes(whole + packet(0x100, True) + packet(0x100, False) + b"\x47yarim")
            self.assertEqual(AdvancedVideoRecorder._snapshot_live_segment(segment).read_bytes(), whole)


if __name__ == "__main__":
    unittest.main()
