"""
Video Recording System - FFmpeg GPU Hızlandırmalı
Screenshot, Video Recording, Instant Replay

GPU Desteği:
- NVIDIA NVENC: h264_nvenc (RTX/GTX)
- AMD AMF: h264_amf (RX/Radeon)
- Intel QSV: h264_qsv (Intel GPU)
- CPU Fallback: libx264

Yakalama:
- ddagrab (Desktop Duplication API) varsa tercih edilir; 60 FPS'i GDI'dan
  çok daha kararlı tutar.
- gdigrab yedek olarak kullanılır.
"""
import math
import os
import re
import time
import subprocess
import threading
import shutil
import tempfile
from pathlib import Path
from datetime import datetime
from PySide6.QtCore import QObject, Signal, QThread
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QGuiApplication
from .i18n import L


RESOLUTION_MAP = {
    "4K": (3840, 2160),
    "1440p": (2560, 1440),
    "1080p": (1920, 1080),
    "720p": (1280, 720),
    "480p": (854, 480),
}

# Instant Replay parça uzunluğu (sn) ve anahtar kare aralığı (sn).
REPLAY_SEGMENT_SECONDS = 5
REPLAY_KEYFRAME_SECONDS = 1
AUDIO_BUFFER_MS = 50


def _creation_flags() -> int:
    return getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _app_temp_dir() -> Path:
    path = Path(tempfile.gettempdir()) / "TaxClip"
    path.mkdir(parents=True, exist_ok=True)
    return path


class VideoRecorder(QObject):
    """Temel video kayıt yöneticisi"""
    
    recording_started = Signal()
    recording_stopped = Signal(str)  # file_path
    replay_saved = Signal(str)  # file_path
    screenshot_taken = Signal(str)  # file_path
    error_occurred = Signal(str)  # error_message
    
    def __init__(self, settings=None):
        super().__init__()
        self.settings = settings
        self.is_recording = False
        self._load_settings()
    
    def _load_settings(self):
        """Ayarları yükle"""
        settings = self.settings or {}
        
        if settings.get("video_save_path"):
            self.output_dir = Path(settings.get("video_save_path"))
        else:
            self.output_dir = Path.home() / "Videos" / "ClipStack"
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        try:
            self.fps = max(1, min(int(settings.get("video_fps", 30) or 30), 120))
        except (TypeError, ValueError):
            self.fps = 30
        
        quality = settings.get("video_quality", "1080p")
        self.max_size = RESOLUTION_MAP.get(quality, RESOLUTION_MAP["1080p"])
        self.resolution = f"{self.max_size[0]}x{self.max_size[1]}"
        
        try:
            self.bitrate = max(500, int(settings.get("video_bitrate", 8000) or 8000))
        except (TypeError, ValueError):
            self.bitrate = 8000
        requested_format = str(settings.get("video_format", "mp4") or "mp4").lower()
        self.format = requested_format if requested_format in {"mp4", "mkv", "webm"} else "mp4"
        try:
            self.replay_buffer_seconds = max(5, int(settings.get("instant_replay_buffer_seconds", 30) or 30))
        except (TypeError, ValueError):
            self.replay_buffer_seconds = 30
        self.record_mic = bool(settings.get("video_record_mic", False))
        self.microphone = settings.get("video_microphone", "default")
        
        print(f"[VIDEO] Ayarlar: {self.fps}FPS, en fazla {self.resolution}, {self.bitrate}kbps")
    
    def reload_settings(self):
        """Ayarları yeniden yükle"""
        if not self.is_recording:
            self._load_settings()
    
    def take_screenshot(self) -> str:
        """Ekran görüntüsü al"""
        try:
            screen = QGuiApplication.primaryScreen()
            if not screen:
                raise Exception(L("Ekran bulunamadı"))
            
            pixmap = screen.grabWindow(0)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"screenshot_{timestamp}.png"
            filepath = self.output_dir / filename
            pixmap.save(str(filepath), "PNG")
            
            self.screenshot_taken.emit(str(filepath))
            return str(filepath)
        except Exception as e:
            self.error_occurred.emit(L('Screenshot hatası: {0}').format(e))
            return ""
    
    def start_recording(self):
        pass
    
    def stop_recording(self) -> str:
        return ""
    
    def save_instant_replay(self) -> str:
        return ""
    
    def start_instant_replay_buffer(self):
        pass
    
    def stop_instant_replay_buffer(self):
        pass
    
    def get_recording_info(self) -> dict:
        return {
            "is_recording": self.is_recording,
            "output_dir": str(self.output_dir),
            "fps": self.fps,
            "resolution": self.resolution,
            "format": self.format
        }


class AdvancedVideoRecorder(VideoRecorder):
    """
    FFmpeg tabanlı ekran kaydedici - GPU hızlandırmalı
    
    Windows'ta ddagrab (yoksa gdigrab) kullanır, GPU encoder ile kodlar.
    """
    
    def __init__(self, settings=None):
        super().__init__(settings)
        self.ffmpeg_process = None
        self.current_output_file = None
        self.start_time = None
        self._encoder = None
        self._ffmpeg_path = None
        self._capture_backend = None
        self._record_log = None
        
        # Instant replay
        self.instant_replay_active = False
        self.instant_replay_process = None
        self._replay_log = None
        self._replay_started_at = None
        self._replay_lock = threading.Lock()
        self._audio_devices = None
        self._audio_offsets: dict = {}
        self._audio_offset_lock = threading.Lock()
        
        # FFmpeg ve encoder kontrol
        self._detect_ffmpeg()
        if self._ffmpeg_path:
            self._detect_encoder()

    def reload_settings(self):
        """Ayarları yeniden yükle ve cihaz cache'ini temizle"""
        if not self.is_recording and not self.instant_replay_active:
            self._audio_devices = None
            VideoRecorder._load_settings(self)

    def _run_process_capture_text(self, args, timeout=10):
        result = subprocess.run(
            args,
            capture_output=True,
            timeout=timeout,
            creationflags=_creation_flags()
        )
        stdout = (result.stdout or b"").decode("utf-8", errors="ignore")
        stderr = (result.stderr or b"").decode("utf-8", errors="ignore")
        return result.returncode, stdout, stderr
    
    def _detect_ffmpeg(self):
        """FFmpeg kurulumunu kontrol et"""
        # Bundled FFmpeg
        app_dir = Path(__file__).parent.parent
        bundled = app_dir / "ffmpeg" / "ffmpeg.exe"
        
        if bundled.exists():
            self._ffmpeg_path = str(bundled)
            print(f"[FFMPEG] Bundled: {bundled}")
            return
        
        # PATH çözümünü bir kez yap ve subprocess'e mutlak yol ver.
        discovered = shutil.which("ffmpeg")
        if discovered:
            self._ffmpeg_path = str(Path(discovered).resolve())
            print(f"[FFMPEG] Sistem: {self._ffmpeg_path}")
            return
        
        # Yaygın konumlar
        common_paths = [
            r"C:\ffmpeg\bin\ffmpeg.exe",
            r"C:\Program Files\ffmpeg\bin\ffmpeg.exe",
            r"C:\tools\ffmpeg\bin\ffmpeg.exe",
        ]
        for path in common_paths:
            if os.path.exists(path):
                self._ffmpeg_path = path
                print(f"[FFMPEG] Bulundu: {path}")
                return
        
        print("[FFMPEG] FFmpeg bulunamadi! Ekran kaydi calismayacak.")
        print("[FFMPEG] Çözüm: https://www.gyan.dev/ffmpeg/builds/ adresinden indirin")
    
    def _detect_encoder(self):
        """En iyi GPU encoder'ı tespit et"""
        if not self._ffmpeg_path:
            return
        
        encoders = [
            ("h264_nvenc", "NVIDIA NVENC"),
            ("h264_amf", "AMD AMF"),
            ("h264_qsv", "Intel QuickSync"),
            ("libx264", "CPU x264"),
        ]
        
        try:
            _, stdout, stderr = self._run_process_capture_text([self._ffmpeg_path, "-hide_banner", "-encoders"], timeout=10)
            output = stdout + stderr
            
            for encoder, name in encoders:
                if encoder in output:
                    if encoder != "libx264":
                        if self._test_encoder(encoder):
                            self._encoder = encoder
                            print(f"[FFMPEG] GPU Encoder: {name}")
                            return
                    else:
                        self._encoder = encoder
                        print(f"[FFMPEG] CPU Encoder: {name}")
                        return
        except Exception as e:
            print(f"[FFMPEG] Encoder tespit hatası: {e}")
        
        self._encoder = "libx264"
        print("[FFMPEG] Fallback: CPU libx264")
    
    def _test_encoder(self, encoder: str) -> bool:
        """GPU encoder'ın çalışıp çalışmadığını test et"""
        if not self._ffmpeg_path:
            return False
        
        try:
            # Minimum 256x256 - NVENC bunu gerektiriyor
            result = subprocess.run(
                [
                    self._ffmpeg_path,
                    "-hide_banner",
                    "-f", "lavfi",
                    "-i", "color=c=black:s=256x256:d=0.1",
                    "-c:v", encoder,
                    "-f", "null",
                    "-"
                ],
                capture_output=True,
                timeout=10,
                creationflags=_creation_flags()
            )
            return result.returncode == 0
        except Exception:
            return False

    def _ensure_capture_backend(self) -> str:
        """ddagrab kullanılabiliyorsa onu, değilse gdigrab'ı seç (sonuç önbelleğe alınır)."""
        if self._capture_backend:
            return self._capture_backend
        backend = "gdigrab"
        try:
            result = subprocess.run(
                [
                    self._ffmpeg_path, "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "ddagrab=framerate=10,hwdownload,format=bgra",
                    "-frames:v", "1", "-f", "null", "-",
                ],
                capture_output=True,
                timeout=10,
                creationflags=_creation_flags(),
            )
            if result.returncode == 0:
                backend = "ddagrab"
        except Exception:
            pass
        self._capture_backend = backend
        print(f"[FFMPEG] Yakalama yöntemi: {backend}")
        return backend
    
    def is_available(self) -> bool:
        """FFmpeg kullanılabilir mi?"""
        return self._ffmpeg_path is not None and self._encoder is not None

    def list_audio_devices(self) -> list[str]:
        """FFmpeg'in gördüğü DirectShow mikrofon aygıtlarını döndür."""
        if self._audio_devices is not None:
            return list(self._audio_devices)

        if not self._ffmpeg_path:
            self._audio_devices = []
            return []

        devices = []
        try:
            _, stdout, stderr = self._run_process_capture_text(
                [self._ffmpeg_path, "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                timeout=10,
            )
            output = stdout + "\n" + stderr
            for line in output.splitlines():
                match = re.search(r'"(.+?)"\s+\(audio\)', line)
                if match:
                    devices.append(match.group(1))
        except Exception as exc:
            print(f"[VIDEO] Mikrofon listesi alınamadı: {exc}")

        self._audio_devices = devices
        return list(devices)

    def _resolve_audio_device(self) -> str | None:
        if not self.record_mic:
            return None

        selected = (self.microphone or "default").strip()
        devices = self.list_audio_devices()

        if selected and selected != "default":
            return selected
        if devices:
            return devices[0]
        return None
    
    def get_encoder_info(self) -> str:
        """Kullanılan encoder bilgisi"""
        if not self._encoder:
            return L("Yok")
        
        names = {
            "h264_nvenc": "NVIDIA NVENC (GPU)",
            "h264_amf": "AMD AMF (GPU)",
            "h264_qsv": "Intel QuickSync (GPU)",
            "libx264": "CPU x264",
        }
        return names.get(self._encoder, self._encoder)

    # === FFmpeg komut parçaları ===

    def _video_input_args(self, region=None) -> list[str]:
        backend = self._ensure_capture_backend()
        if backend == "ddagrab":
            opts = [f"framerate={self.fps}", "draw_mouse=1"]
            if region:
                x, y, w, h = region
                opts += [f"offset_x={int(x)}", f"offset_y={int(y)}", f"video_size={int(w)}x{int(h)}"]
            return [
                "-thread_queue_size", "1024",
                "-f", "lavfi",
                "-i", "ddagrab=" + ":".join(opts) + ",hwdownload,format=bgra",
            ]

        args = [
            "-f", "gdigrab",
            "-thread_queue_size", "1024",
            "-framerate", str(self.fps),
            "-draw_mouse", "1",
        ]
        if region:
            x, y, w, h = region
            args += [
                "-offset_x", str(int(x)),
                "-offset_y", str(int(y)),
                "-video_size", f"{int(w)}x{int(h)}",
            ]
        return args + ["-i", "desktop"]

    @staticmethod
    def _dshow_audio_args(audio_device: str) -> list[str]:
        # dshow'un varsayılan 500 ms ses tamponu sesi görüntünün gerisinde bırakır.
        return [
            "-f", "dshow",
            "-thread_queue_size", "1024",
            "-rtbufsize", "64M",
            "-audio_buffer_size", str(AUDIO_BUFFER_MS),
            "-i", f"audio={audio_device}",
        ]

    def _measure_audio_offset(self, audio_device: str) -> float:
        """
        FFmpeg her girişin zaman damgasını kendi ilk paketine göre sıfırlar. Görüntü
        girişi önce açıldığı için ilk karesi mikrofon açılmadan yakalanır ve ses bu
        açılış süresi kadar önde kalır. Gerçek farkı duvar saatiyle bir kez ölç.
        """
        key = (self._ensure_capture_backend(), audio_device)
        with self._audio_offset_lock:
            if key in self._audio_offsets:
                return self._audio_offsets[key]
            offset = 0.0
            try:
                video_args = self._video_input_args()
                video_args = ["-use_wallclock_as_timestamps", "1"] + video_args
                cmd = (
                    [self._ffmpeg_path, "-hide_banner", "-loglevel", "info"]
                    + video_args
                    + ["-use_wallclock_as_timestamps", "1"]
                    + self._dshow_audio_args(audio_device)
                    + ["-map", "0:v:0", "-map", "1:a:0", "-frames:v", "1", "-f", "null", "-"]
                )
                _, stdout, stderr = self._run_process_capture_text(cmd, timeout=15)
                starts = [float(x) for x in re.findall(r"start: (\d+\.\d+)", stdout + stderr)]
                if len(starts) >= 2:
                    # İlk ses paketi tampon dolunca okunur; örnekler tampon süresi kadar öncedir.
                    measured = starts[1] - AUDIO_BUFFER_MS / 1000.0 - starts[0]
                    offset = max(0.0, min(measured, 2.0))
                    print(f"[VIDEO] Ses/görüntü başlangıç farkı: {measured * 1000:.0f} ms")
            except Exception as exc:
                print(f"[VIDEO] Ses senkron ölçümü başarısız: {exc}")
            self._audio_offsets[key] = offset
            return offset

    def _audio_input_args(self) -> list[str]:
        audio_device = self._resolve_audio_device()
        if not audio_device:
            if self.record_mic:
                print("[VIDEO] Mikrofon kaydı açık ama kullanılabilir mikrofon bulunamadı; sessiz kayıt yapılacak.")
            return []
        print(f"[VIDEO] Mikrofon girişi: {audio_device}")
        offset = self._measure_audio_offset(audio_device)
        args = self._dshow_audio_args(audio_device)
        if offset >= 0.005:
            args = ["-itsoffset", f"{offset:.3f}"] + args
        return args

    def _video_filter(self) -> str:
        max_w, max_h = self.max_size
        # Kaynak seçilen çözünürlükten büyükse en-boy oranını koruyarak küçült, asla büyütme.
        return (
            f"scale=w='min({max_w}\\,iw)':h='min({max_h}\\,ih)'"
            ":force_original_aspect_ratio=decrease:force_divisible_by=2"
        )

    def _video_codec_args(self, keyframe_seconds: float, h264_only: bool = False) -> list[str]:
        b = self.bitrate
        gop = max(1, int(round(self.fps * keyframe_seconds)))
        if self.format == "webm" and not h264_only:
            return [
                "-c:v", "libvpx-vp9",
                "-deadline", "realtime", "-cpu-used", "8", "-row-mt", "1",
                "-b:v", f"{b}k", "-maxrate", f"{int(b * 1.5)}k", "-bufsize", f"{b * 2}k",
                "-g", str(gop),
                "-pix_fmt", "yuv420p",
            ]

        enc = self._encoder
        args = ["-c:v", enc]
        if enc == "h264_nvenc":
            args += [
                "-preset", "p4", "-tune", "hq", "-rc", "vbr",
                "-b:v", f"{b}k", "-maxrate", f"{int(b * 1.5)}k", "-bufsize", f"{b * 2}k",
                "-forced-idr", "1",
            ]
        elif enc == "h264_amf":
            args += [
                "-usage", "transcoding", "-quality", "balanced", "-rc", "vbr_peak",
                "-b:v", f"{b}k", "-maxrate", f"{int(b * 1.5)}k", "-bufsize", f"{b * 2}k",
            ]
        elif enc == "h264_qsv":
            args += [
                "-preset", "faster",
                "-b:v", f"{b}k", "-maxrate", f"{int(b * 1.5)}k", "-bufsize", f"{b * 2}k",
            ]
        else:  # libx264
            args += [
                "-preset", "superfast",
                "-b:v", f"{b}k", "-maxrate", f"{int(b * 1.5)}k", "-bufsize", f"{b * 2}k",
            ]
        args += [
            "-g", str(gop),
            "-pix_fmt", "nv12" if enc == "h264_qsv" else "yuv420p",
        ]
        return args

    def _audio_codec_args(self, h264_only: bool = False) -> list[str]:
        codec = ["-c:a", "libopus", "-b:a", "128k"] if (self.format == "webm" and not h264_only) else ["-c:a", "aac", "-b:a", "160k"]
        # async: ses kartı saati ile sistem saati arasındaki kaymayı uzun kayıtlarda düzeltir.
        return ["-af", "aresample=async=1000:first_pts=0"] + codec + ["-ar", "48000", "-ac", "2"]

    def _build_capture_args(self, region=None, *, keyframe_seconds: float, h264_only: bool = False) -> list[str]:
        cmd = [self._ffmpeg_path, "-hide_banner", "-nostats", "-loglevel", "warning", "-y"]
        cmd += self._video_input_args(region)
        audio = self._audio_input_args()
        cmd += audio
        cmd += ["-map", "0:v:0"]
        if audio:
            cmd += ["-map", "1:a:0"]
        cmd += ["-vf", self._video_filter(), "-fps_mode", "cfr", "-r", str(self.fps)]
        cmd += self._video_codec_args(keyframe_seconds, h264_only=h264_only)
        if audio:
            cmd += self._audio_codec_args(h264_only=h264_only)
        else:
            cmd += ["-an"]
        return cmd

    def _build_command(self, region=None) -> list:
        """Normal kayıt için FFmpeg komutu"""
        cmd = self._build_capture_args(region, keyframe_seconds=2)
        if self.format == "mp4":
            cmd += ["-movflags", "+faststart"]
        cmd.append(self.current_output_file)
        return cmd

    @staticmethod
    def _open_log(name: str):
        try:
            return open(_app_temp_dir() / name, "w", encoding="utf-8", errors="replace")
        except OSError:
            return subprocess.DEVNULL

    @staticmethod
    def _close_log(handle):
        if handle not in (None, subprocess.DEVNULL):
            try:
                handle.close()
            except Exception:
                pass

    @staticmethod
    def _log_tail(name: str, lines: int = 6) -> str:
        try:
            text = (_app_temp_dir() / name).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""
        tail = [ln.strip() for ln in text.splitlines() if ln.strip()][-lines:]
        return "\n".join(tail)

    def _spawn(self, cmd: list[str], log_handle):
        # stderr okunmayan bir PIPE'a yazılırsa tampon dolunca FFmpeg bloklanır
        # (kare düşmesi, ses kayması, donma). Bu yüzden log dosyasına yönlendirilir.
        return subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=log_handle,
            creationflags=_creation_flags(),
        )

    @staticmethod
    def _graceful_stop(process, timeout: float) -> None:
        try:
            process.stdin.write(b"q")
            process.stdin.flush()
        except Exception:
            pass
        try:
            process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            print("[FFMPEG] Timeout, zorla kapatılıyor...")
            process.terminate()
            try:
                process.wait(timeout=3)
            except Exception:
                process.kill()
    
    def start_recording(self, region=None):
        """
        Ekran kaydını başlat
        
        Args:
            region: (x, y, width, height) tuple - None ise tam ekran
        """
        if self.is_recording:
            print("[FFMPEG] Zaten kayıt yapılıyor!")
            return False
        
        if not self.is_available():
            self.error_occurred.emit(L("FFmpeg bulunamadı! Lütfen FFmpeg'i yükleyin.\nhttps://www.gyan.dev/ffmpeg/builds/"))
            return False
        
        try:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"recording_{timestamp}.{self.format}"
            self.current_output_file = str(self.output_dir / filename)
            
            cmd = self._build_command(region)
            print(f"[FFMPEG] Başlatılıyor: {self.fps} FPS, {self._encoder}, {self._capture_backend}")
            print(f"[FFMPEG] Komut: {' '.join(cmd)}")
            
            self._record_log = self._open_log("ffmpeg_record.log")
            self.ffmpeg_process = self._spawn(cmd, self._record_log)
            
            self.is_recording = True
            self.start_time = time.time()
            self.recording_started.emit()
            
            print(f"[FFMPEG] Kayıt başladı: {self.current_output_file}")
            return True
            
        except Exception as e:
            if self.ffmpeg_process and self.ffmpeg_process.poll() is None:
                self.ffmpeg_process.kill()
            self.ffmpeg_process = None
            self._close_log(self._record_log)
            self._record_log = None
            self.error_occurred.emit(L('Kayıt başlatılamadı: {0}').format(e))
            self.is_recording = False
            return False
    
    def stop_recording(self) -> str:
        """Kaydı durdur"""
        if not self.is_recording or not self.ffmpeg_process:
            return ""
        
        output_file = self.current_output_file
        
        try:
            # +faststart, kapanışta dosyayı yeniden yazar; uzun kayıtlarda zaman alabilir.
            self._graceful_stop(self.ffmpeg_process, timeout=20)
            duration = time.time() - self.start_time if self.start_time else 0
            print(f"[FFMPEG] Kayıt durduruldu: {duration:.1f}s")
        except Exception as e:
            print(f"[FFMPEG] Durdurma hatası: {e}")
        finally:
            self.is_recording = False
            self.ffmpeg_process = None
            self.start_time = None
            self._close_log(self._record_log)
            self._record_log = None
        
        if output_file and os.path.exists(output_file) and os.path.getsize(output_file) > 0:
            self.recording_stopped.emit(output_file)
            return output_file

        detail = self._log_tail("ffmpeg_record.log")
        self.recording_stopped.emit("")
        self.error_occurred.emit(L("Kayıt dosyası oluşturulamadı.") + (f"\n\n{detail}" if detail else ""))
        return ""

    def check_processes(self) -> None:
        """Beklenmedik şekilde kapanan FFmpeg süreçlerini tespit et ve bildir."""
        if self.is_recording and self.ffmpeg_process and self.ffmpeg_process.poll() is not None:
            output_file = self.current_output_file
            self.is_recording = False
            self.ffmpeg_process = None
            self.start_time = None
            self._close_log(self._record_log)
            self._record_log = None
            detail = self._log_tail("ffmpeg_record.log")
            if output_file and os.path.exists(output_file) and os.path.getsize(output_file) > 0:
                self.recording_stopped.emit(output_file)
            else:
                self.recording_stopped.emit("")
            self.error_occurred.emit(L("FFmpeg kaydı beklenmedik şekilde durdu.") + (f"\n\n{detail}" if detail else ""))

        if self.instant_replay_active and self.instant_replay_process and self.instant_replay_process.poll() is not None:
            self.instant_replay_active = False
            self.instant_replay_process = None
            self._close_log(self._replay_log)
            self._replay_log = None
            detail = self._log_tail("ffmpeg_replay.log")
            self.error_occurred.emit(L("Instant Replay arka plan kaydı durdu.") + (f"\n\n{detail}" if detail else ""))
    
    def get_recording_duration(self) -> float:
        """Mevcut kayıt süresi (saniye)"""
        if self.is_recording and self.start_time:
            return time.time() - self.start_time
        return 0.0
    
    def get_recording_info(self) -> dict:
        """Kayıt bilgileri"""
        return {
            "is_recording": self.is_recording,
            "output_dir": str(self.output_dir),
            "fps": self.fps,
            "encoder": self.get_encoder_info(),
            "format": self.format,
            "current_file": self.current_output_file,
            "duration": self.get_recording_duration(),
            "available": self.is_available()
        }
    
    # === INSTANT REPLAY ===

    @staticmethod
    def _replay_dir() -> Path:
        path = _app_temp_dir() / "replay"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _clear_replay_segments(self) -> None:
        for seg in self._replay_dir().glob("replay_*.ts"):
            try:
                seg.unlink()
            except OSError:
                pass

    def _replay_segment_count(self) -> int:
        # +2: yazılmakta olan parça ve kayıt sırasında sarılma payı.
        return math.ceil(self.replay_buffer_seconds / REPLAY_SEGMENT_SECONDS) + 2
    
    def start_instant_replay_buffer(self):
        """Arka planda sürekli kayıt (son N saniye buffer)"""
        if self.instant_replay_active:
            return True
        if not self.is_available():
            self.error_occurred.emit(L("FFmpeg bulunamadı! Lütfen FFmpeg'i yükleyin.\nhttps://www.gyan.dev/ffmpeg/builds/"))
            return False
        
        try:
            self._clear_replay_segments()
            # MPEG-TS parçaları yazılırken de okunabilir; MP4 parçaları kapanmadan okunamaz.
            segment_pattern = str(self._replay_dir() / "replay_%03d.ts")
            cmd = self._build_capture_args(keyframe_seconds=REPLAY_KEYFRAME_SECONDS, h264_only=True)
            cmd += [
                "-force_key_frames", f"expr:gte(t,n_forced*{REPLAY_KEYFRAME_SECONDS})",
                "-f", "segment",
                "-segment_time", str(REPLAY_SEGMENT_SECONDS),
                "-segment_format", "mpegts",
                "-segment_wrap", str(self._replay_segment_count()),
                "-reset_timestamps", "1",
                segment_pattern,
            ]
            print(f"[INSTANT REPLAY] Komut: {' '.join(cmd)}")
            
            self._replay_log = self._open_log("ffmpeg_replay.log")
            self.instant_replay_process = self._spawn(cmd, self._replay_log)
            self._replay_started_at = time.time()
            self.instant_replay_active = True
            print(f"[INSTANT REPLAY] Buffer başladı ({self.replay_buffer_seconds}s)")
            return True
            
        except Exception as e:
            if self.instant_replay_process and self.instant_replay_process.poll() is None:
                self.instant_replay_process.kill()
            self.instant_replay_process = None
            self.instant_replay_active = False
            self._close_log(self._replay_log)
            self._replay_log = None
            print(f"[INSTANT REPLAY] Başlatma hatası: {e}")
            self.error_occurred.emit(L('Instant Replay başlatılamadı: {0}').format(e))
            return False
    
    def stop_instant_replay_buffer(self):
        """Instant Replay buffer'ı durdur"""
        if not self.instant_replay_active or not self.instant_replay_process:
            self.instant_replay_active = False
            return
        
        with self._replay_lock:
            try:
                self._graceful_stop(self.instant_replay_process, timeout=5)
            except Exception as e:
                print(f"[INSTANT REPLAY] Durdurma hatası: {e}")
            self.instant_replay_active = False
            self.instant_replay_process = None
            self._replay_started_at = None
            self._close_log(self._replay_log)
            self._replay_log = None
            self._clear_replay_segments()
        print("[INSTANT REPLAY] Buffer durduruldu")

    def _select_replay_segments(self) -> tuple[list[Path], float]:
        """Son N saniyeyi kapsayan parçaları (eskiden yeniye) ve ilk parçadaki atlama süresini döndür."""
        segments = []
        for seg in self._replay_dir().glob("replay_*.ts"):
            try:
                st = seg.stat()
            except OSError:
                continue
            if st.st_size > 0:
                segments.append((st.st_mtime, seg))
        if not segments:
            return [], 0.0
        # segment_wrap dosya adlarını yeniden kullandığı için sıralama ada değil zamana göre.
        segments.sort(key=lambda item: item[0])
        files = [seg for _, seg in segments]

        current = files[-1]
        if len(files) >= 2:
            current_duration = max(0.0, time.time() - segments[-2][0])
        else:
            current_duration = max(0.0, time.time() - (self._replay_started_at or time.time()))
        current_duration = min(current_duration, float(REPLAY_SEGMENT_SECONDS))

        remaining = max(0.0, self.replay_buffer_seconds - current_duration)
        complete = files[:-1]
        needed = math.ceil(remaining / REPLAY_SEGMENT_SECONDS) if remaining > 0 else 0
        chosen = complete[-needed:] if needed else []
        excess = len(chosen) * REPLAY_SEGMENT_SECONDS + current_duration - self.replay_buffer_seconds
        inpoint = float(math.floor(excess)) if chosen and excess >= 1 else 0.0
        return chosen + [current], inpoint

    @staticmethod
    def _snapshot_live_segment(segment: Path) -> Path:
        """
        Yazılmakta olan parçanın, son tam karede biten kopyasını çıkar.

        FFmpeg dosyayı kare sınırına bakmadan boşalttığı için son kare yarım
        kalabilir; olduğu gibi birleştirilirse videonun sonu bozuk çözülür.
        """
        packet, video_pid = 188, 0x100  # MPEG-TS paketi; ffmpeg ilk akışa 0x100 verir
        data = segment.read_bytes()
        end = len(data) // packet * packet
        for pos in range(end - packet, 0, -packet):
            if data[pos] != 0x47:
                break
            starts_unit = data[pos + 1] & 0x40
            if starts_unit and ((data[pos + 1] & 0x1F) << 8 | data[pos + 2]) == video_pid:
                end = pos
                break
        snapshot = segment.with_name("live_snapshot.ts")
        snapshot.write_bytes(data[:end])
        return snapshot

    def _concat_segments(self, segments: list[Path], inpoint: float, output_file: str) -> bool:
        concat_handle = tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", suffix=".txt", prefix="taxclip-concat-",
            dir=self._replay_dir(), delete=False,
        )
        concat_file = concat_handle.name
        with concat_handle as f:
            for index, seg in enumerate(segments):
                safe_seg = str(Path(seg).resolve()).replace("'", "'\\''")
                f.write(f"file '{safe_seg}'\n")
                if index == 0 and inpoint > 0:
                    f.write(f"inpoint {inpoint:.3f}\n")
        try:
            result = subprocess.run(
                [
                    self._ffmpeg_path, "-hide_banner", "-loglevel", "error", "-y",
                    "-f", "concat", "-safe", "0",
                    "-i", concat_file,
                    "-map", "0",
                    "-c", "copy",
                    "-avoid_negative_ts", "make_zero",
                    "-movflags", "+faststart",
                    output_file,
                ],
                capture_output=True,
                creationflags=_creation_flags(),
                timeout=60,
            )
            if result.returncode != 0:
                print(f"[INSTANT REPLAY] Birleştirme hatası: {(result.stderr or b'').decode('utf-8', 'ignore')[-500:]}")
            return result.returncode == 0 and os.path.exists(output_file) and os.path.getsize(output_file) > 0
        finally:
            try:
                os.remove(concat_file)
            except OSError:
                pass
    
    def save_instant_replay(self) -> str:
        """Son N saniyeyi kaydet"""
        if not self.instant_replay_active:
            self.error_occurred.emit(L("Instant Replay aktif değil! Önce Video Kayıt sekmesinden Instant Replay'i açın."))
            return ""
        
        try:
            with self._replay_lock:
                segments, inpoint = self._select_replay_segments()
                if not segments:
                    self.error_occurred.emit(L("Henüz kaydedilecek görüntü yok, birkaç saniye sonra tekrar deneyin."))
                    return ""

                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                output_file = str(self.output_dir / f"instant_replay_{timestamp}.mp4")

                live = None
                try:
                    live = self._snapshot_live_segment(segments[-1])
                    if live.stat().st_size > 0:
                        segments = segments[:-1] + [live]
                except OSError as exc:
                    print(f"[INSTANT REPLAY] Son parça kopyalanamadı: {exc}")

                ok = self._concat_segments(segments, inpoint, output_file)
                if not ok and len(segments) > 1:
                    # Yazılmakta olan son parça okunamadıysa onsuz dene.
                    ok = self._concat_segments(segments[:-1], inpoint, output_file)
                if live is not None:
                    live.unlink(missing_ok=True)
                if not ok:
                    self.error_occurred.emit(L("Instant Replay kaydedilemedi."))
                    return ""

            print(f"[INSTANT REPLAY] Kaydedildi: {output_file}")
            self.replay_saved.emit(output_file)
            return output_file
            
        except Exception as e:
            self.error_occurred.emit(L('Instant Replay hatası: {0}').format(e))
            return ""


class RecordingThread(QThread):
    """Kayıt durumunu izleyen arka plan thread'i"""
    
    duration_updated = Signal(float)
    recording_error = Signal(str)
    
    def __init__(self, recorder: AdvancedVideoRecorder):
        super().__init__()
        self.recorder = recorder
        self._running = False
    
    def run(self):
        """Kayıt süresini izle"""
        self._running = True
        
        while self._running and self.recorder.is_recording:
            duration = self.recorder.get_recording_duration()
            self.duration_updated.emit(duration)
            
            if self.recorder.ffmpeg_process:
                poll = self.recorder.ffmpeg_process.poll()
                if poll is not None and poll != 0:
                    self.recording_error.emit(L("FFmpeg beklenmedik şekilde kapandı!"))
                    break
            
            self.msleep(500)
    
    def stop(self):
        """Thread'i durdur"""
        self._running = False
        self.wait(2000)


def get_video_recorder(settings=None, use_advanced: bool = True):
    """Video recorder factory"""
    if use_advanced:
        return AdvancedVideoRecorder(settings)
    return VideoRecorder(settings)


# Test
if __name__ == "__main__":
    recorder = AdvancedVideoRecorder()
    
    print("\n=== FFmpeg Video Recorder Test ===")
    print(f"FFmpeg: {'OK' if recorder._ffmpeg_path else 'YOK'}")
    print(f"Encoder: {recorder.get_encoder_info()}")
    print(f"Kullanılabilir: {'OK' if recorder.is_available() else 'YOK'}")
    
    if recorder.is_available():
        print("\n5 saniyelik test kaydı...")
        if recorder.start_recording():
            time.sleep(5)
            output = recorder.stop_recording()
            print(f"Kayıt: {output}")
