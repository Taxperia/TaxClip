"""
Video Control Widget v2 - Minimal tasarım, SVG iconlar
"""
from pathlib import Path

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QMessageBox
)
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont

from ..utils import icon_pixmap
from ..i18n import L


class VideoControlWidgetV2(QWidget):
    """Video kontrol - Minimal tasarım"""

    replay_saved = Signal(str)
    
    def __init__(self, parent=None, settings=None):
        super().__init__(parent)
        
        self.settings = settings
        self.is_recording = False
        self.recording_time = 0
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._update_timer)
        self._watchdog = QTimer(self)
        self._watchdog.setInterval(1000)
        self._watchdog.timeout.connect(self._check_processes)
        
        # Kayıt yolunu al
        if settings and settings.get("video_save_path"):
            self.output_dir = Path(settings.get("video_save_path"))
        else:
            self.output_dir = Path.home() / "Videos" / "ClipStack"
        
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # Video recorder instance
        from ..video_recorder import get_video_recorder
        self.video_recorder = get_video_recorder(settings, use_advanced=True)
        
        # Video recorder sinyallerini bağla
        self.video_recorder.recording_started.connect(self._on_recording_started)
        self.video_recorder.recording_stopped.connect(self._on_recording_stopped)
        self.video_recorder.replay_saved.connect(self._on_replay_saved)
        self.video_recorder.screenshot_taken.connect(self._on_screenshot_taken)
        self.video_recorder.error_occurred.connect(self._on_error)
        
        # Recording overlay (NVIDIA ShadowPlay gibi)
        from .recording_overlay import RecordingOverlay
        self.recording_overlay = RecordingOverlay()
        self._icon_specs = {}
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(40, 40, 40, 40)
        layout.setSpacing(30)
        
        # Spacer üst
        layout.addStretch(1)
        
        # Butonlar - ortalanmış
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(30)
        btn_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        # Screenshot butonu
        self.btn_screenshot = self._create_icon_button(
            "camera",
            L("Ekran Görüntüsü"),
            "#00D9FF"  # Cyan - modern ve profesyonel
        )
        self.btn_screenshot.clicked.connect(self._take_screenshot)
        btn_layout.addWidget(self.btn_screenshot)
        
        # Kayıt butonu
        self.btn_record = self._create_icon_button(
            "record",
            L("Kayıt Başlat"),
            "#FF3366"  # Parlak kırmızı - NVIDIA gibi
        )
        self.btn_record.clicked.connect(self._toggle_recording)
        btn_layout.addWidget(self.btn_record)
        
        # Instant replay butonu
        self.btn_instant = self._create_icon_button(
            "replay",
            L("Instant Replay (arka planda son kısmı tutar)"),
            "#FFB800"  # Altın sarısı - dikkat çekici
        )
        self.btn_instant.setCheckable(True)
        self.btn_instant.clicked.connect(self._toggle_instant_replay)
        btn_layout.addWidget(self.btn_instant)
        
        layout.addLayout(btn_layout)

        # Instant Replay kaydet butonu (yalnız buffer açıkken görünür)
        self.btn_save_replay = QPushButton()
        self.btn_save_replay.setObjectName("SaveReplayBtn")
        self.btn_save_replay.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save_replay.setMinimumHeight(38)
        self.btn_save_replay.setStyleSheet("""
            QPushButton#SaveReplayBtn {
                background: rgba(255, 184, 0, 0.14);
                color: #FFB800;
                border: 1px solid rgba(255, 184, 0, 0.6);
                border-radius: 10px;
                padding: 6px 18px;
                font-weight: 600;
            }
            QPushButton#SaveReplayBtn:hover { background: rgba(255, 184, 0, 0.24); }
            QPushButton#SaveReplayBtn:pressed { background: rgba(255, 184, 0, 0.34); }
        """)
        self.btn_save_replay.clicked.connect(self.save_instant_replay)
        self.btn_save_replay.hide()
        save_row = QHBoxLayout()
        save_row.setAlignment(Qt.AlignmentFlag.AlignCenter)
        save_row.addWidget(self.btn_save_replay)
        layout.addLayout(save_row)
        
        # Status
        self.status_lbl = QLabel("")
        self.status_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setFont(QFont("Segoe UI", 11))
        self.status_lbl.setStyleSheet("color: #6c757d;")
        layout.addWidget(self.status_lbl)
        
        # Timer
        self.timer_lbl = QLabel("")
        self.timer_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.timer_lbl.setFont(QFont("Segoe UI", 20, QFont.Weight.Bold))
        self.timer_lbl.setStyleSheet("color: #F44336; margin-top: 20px;")
        self.timer_lbl.hide()
        layout.addWidget(self.timer_lbl)
        
        # Spacer alt
        layout.addStretch(1)
        self._refresh_save_replay_text()

    def _create_icon_button(self, icon_name: str, tooltip: str, color: str) -> QPushButton:
        """Asset tabanlı ikon butonu."""
        btn = QPushButton()
        btn.setFixedSize(100, 100)
        btn.setToolTip(tooltip)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)

        icon_map = {
            "camera": "assets/icons/video_camera.svg",
            "record": "assets/icons/video_record.svg",
            "replay": "assets/icons/video_replay.svg",
        }
        self._icon_specs[btn] = {
            "default_icon": icon_map.get(icon_name, "assets/icons/video_camera.svg"),
            "active_icon": "assets/icons/video_stop.svg" if icon_name == "record" else icon_map.get(icon_name, "assets/icons/video_camera.svg"),
            "accent": color,
            "tooltip": tooltip,
            "active_tooltip": L("Kayıt Durdur") if icon_name == "record" else tooltip,
        }
        self._apply_button_visuals(btn, active=False)
        return btn

    def _apply_button_visuals(self, btn: QPushButton, *, active: bool):
        spec = self._icon_specs[btn]
        accent = spec["accent"]
        icon_path = spec["active_icon"] if active else spec["default_icon"]
        icon_color = "#F8FAFC" if active else accent
        border_alpha = 1.0 if active else 0.78
        idle_bg = "rgba(15, 23, 42, 0.22)"
        hover_bg = "rgba(255, 255, 255, 0.08)"
        pressed_bg = "rgba(255, 255, 255, 0.14)"
        active_bg = accent
        active_hover = self._adjust_color(accent, 1.08)
        active_pressed = self._adjust_color(accent, 0.92)

        pixmap = icon_pixmap(icon_path, size=60, color=icon_color)
        btn.setIcon(pixmap)
        btn.setIconSize(pixmap.size())
        btn.setText("")
        btn.setToolTip(spec["active_tooltip"] if active else spec["tooltip"])
        btn.setStyleSheet(f"""
            QPushButton {{
                background: {active_bg if active else idle_bg};
                border: 2px solid {self._with_alpha(accent, border_alpha)};
                border-radius: 20px;
                padding: 0;
            }}
            QPushButton:hover {{
                background: {active_hover if active else hover_bg};
                border: 2px solid {accent};
            }}
            QPushButton:pressed {{
                background: {active_pressed if active else pressed_bg};
            }}
            QPushButton:checked {{
                background: {active_bg};
                border: 2px solid {accent};
            }}
        """)

    @staticmethod
    def _with_alpha(color: str, alpha: float) -> str:
        qcolor = QColor(color)
        qcolor.setAlphaF(max(0.0, min(alpha, 1.0)))
        return qcolor.name(QColor.NameFormat.HexArgb)

    @staticmethod
    def _adjust_color(color: str, factor: float) -> str:
        qcolor = QColor(color)
        if not qcolor.isValid():
            return color
        if factor >= 1.0:
            return qcolor.lighter(int(factor * 100)).name()
        return qcolor.darker(int((1 / max(factor, 0.01)) * 100)).name()

    def _replay_seconds(self) -> int:
        return int(getattr(self.video_recorder, "replay_buffer_seconds", 30) or 30)

    def _refresh_save_replay_text(self):
        secs = self._replay_seconds()
        label = L('{0} dk').format(secs // 60) if secs % 60 == 0 else L('{0} sn').format(secs)
        self.btn_save_replay.setText(L('Son {0} kaydet').format(label))
        hotkey = (self.settings.get("hotkey_instant_replay", "") if self.settings else "") or ""
        tip = L("Instant Replay arabelleğini video olarak kaydet")
        self.btn_save_replay.setToolTip(f"{tip} ({hotkey})" if hotkey else tip)

    def _flash_status(self, text: str, ms: int = 3000):
        self.status_lbl.setText(text)
        QTimer.singleShot(ms, lambda t=text: self.status_lbl.text() == t and self.status_lbl.setText(""))

    def _update_watchdog(self):
        if self.is_recording or self.btn_instant.isChecked():
            self._watchdog.start()
        else:
            self._watchdog.stop()

    def _check_processes(self):
        if hasattr(self.video_recorder, "check_processes"):
            self.video_recorder.check_processes()
        if self.btn_instant.isChecked() and not getattr(self.video_recorder, "instant_replay_active", False):
            self._set_replay_ui(False)
        self._update_watchdog()

    def _sync_overlay(self):
        """Overlay'i aktif kayıt moduna göre göster/gizle (normal kayıt öncelikli)."""
        mic_enabled = self.settings.get("video_record_mic", False) if self.settings else False
        if self.is_recording:
            self.recording_overlay.show_recording(mic_enabled=mic_enabled, is_instant_replay=False)
        elif self.btn_instant.isChecked():
            self.recording_overlay.update_time("REPLAY")
            self.recording_overlay.show_recording(mic_enabled=mic_enabled, is_instant_replay=True)
        else:
            self.recording_overlay.hide_recording()
    
    def _take_screenshot(self):
        """Ekran görüntüsü al"""
        self.video_recorder.take_screenshot()
    
    def _on_screenshot_taken(self, filepath: str):
        """Screenshot alındı sinyali"""
        self._flash_status(L('✅ Kaydedildi: {0}').format(Path(filepath).name))
    
    def _on_error(self, error_msg: str):
        """Hata oluştu sinyali"""
        QMessageBox.critical(self, L("Hata"), error_msg)
    
    def toggle_recording(self):
        """Kayıt başlat/durdur (kısayol tarafından da kullanılır)"""
        if not self.is_recording:
            self.video_recorder.start_recording()
        else:
            self.video_recorder.stop_recording()

    _toggle_recording = toggle_recording
    
    def _on_recording_started(self):
        """Kayıt başladı sinyali"""
        self.is_recording = True
        self.recording_time = 0
        self._apply_button_visuals(self.btn_record, active=True)
        
        self.status_lbl.setText(L("🔴 Kayıt ediliyor..."))
        self.timer_lbl.setText("00:00")
        self.recording_overlay.update_time("00:00")
        self.timer_lbl.show()
        self.timer.start(1000)
        self._sync_overlay()
        self._update_watchdog()
    
    def _on_recording_stopped(self, filepath: str):
        """Kayıt durdu sinyali"""
        self.is_recording = False
        self.timer.stop()
        self._apply_button_visuals(self.btn_record, active=False)
        self.timer_lbl.hide()
        self._sync_overlay()
        self._update_watchdog()
        if filepath:
            self._flash_status(L('✅ Kaydedildi: {0}').format(Path(filepath).name))
        else:
            self.status_lbl.setText("")
    
    def _update_timer(self):
        """Timer güncelle"""
        self.recording_time += 1
        minutes = self.recording_time // 60
        seconds = self.recording_time % 60
        time_str = f"{minutes:02d}:{seconds:02d}"
        self.timer_lbl.setText(time_str)
        self.recording_overlay.update_time(time_str)

    def _set_replay_ui(self, active: bool):
        self.btn_instant.setChecked(active)
        self._apply_button_visuals(self.btn_instant, active=active)
        self._refresh_save_replay_text()
        self.btn_save_replay.setVisible(active)
        self._sync_overlay()
        self._update_watchdog()
    
    def _toggle_instant_replay(self):
        """Instant replay aç/kapat"""
        if self.btn_instant.isChecked():
            ok = bool(self.video_recorder.start_instant_replay_buffer())
            self._set_replay_ui(ok)
            if ok:
                self._flash_status(L('🔄 Instant Replay aktif — son {0} sn tutuluyor').format(self._replay_seconds()))
        else:
            self.video_recorder.stop_instant_replay_buffer()
            self._set_replay_ui(False)
            self._flash_status(L("⏸️ Instant Replay kapatıldı"), 2000)
    
    def save_instant_replay(self) -> str:
        """Instant Replay'i kaydet (buton ve kısayol ile çağrılır)"""
        if not self.btn_instant.isChecked():
            self._on_error(L("Instant Replay kapalı. Önce Video Kayıt sekmesinden Instant Replay'i açın."))
            return ""
        self.status_lbl.setText(L("💾 Instant Replay kaydediliyor..."))
        self.status_lbl.repaint()
        return self.video_recorder.save_instant_replay() or ""

    def _on_replay_saved(self, filepath: str):
        self._flash_status(L('✅ Replay kaydedildi: {0}').format(Path(filepath).name))
        self.replay_saved.emit(filepath)
    
    def reload_settings(self):
        """Ayarları yeniden yükle"""
        if hasattr(self.video_recorder, 'reload_settings'):
            self.video_recorder.reload_settings()
        self._refresh_save_replay_text()

    def shutdown(self):
        """Uygulama kapanırken açık FFmpeg süreçlerini düzgünce kapat."""
        try:
            if self.is_recording:
                self.video_recorder.stop_recording()
            if getattr(self.video_recorder, "instant_replay_active", False):
                self.video_recorder.stop_instant_replay_buffer()
        except Exception as exc:
            print(f"[VIDEO] Kapatma hatası: {exc}")
