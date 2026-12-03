"""README + tanıtım videosu için tüm ekran görüntüleri (offscreen; ekranda pencere açmaz).

python capture_all.py <proje> <çıktı>
"""
import sys, os, tempfile, base64
os.environ["QT_QPA_PLATFORM"] = "offscreen"
proj, OUTS = sys.argv[1], os.path.abspath(sys.argv[2])
sys.path.insert(0, proj); os.chdir(proj)
from pathlib import Path
from datetime import datetime, timedelta
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer, QByteArray, QBuffer, QIODevice, QPoint, Qt, QRectF, QEventLoop
from PySide6.QtGui import QImage, QColor, QPainter, QLinearGradient, QFont, QFontDatabase

app = QApplication([])
for f in ("segoeui.ttf", "segoeuib.ttf", "seguisb.ttf", "consola.ttf", "seguiemj.ttf", "seguisym.ttf"):
    p = "C:/Windows/Fonts/" + f
    if os.path.exists(p):
        QFontDatabase.addApplicationFont(p)
app.setFont(QFont("Segoe UI", 9))
from clipstack.i18n import i18n
i18n.load_language("tr")
from clipstack.theme_manager import theme_manager
from clipstack.settings import Settings
from clipstack.storage import Storage, ClipItemType

OUT = Path(OUTS); OUT.mkdir(parents=True, exist_ok=True)
(OUT / "themes").mkdir(exist_ok=True)
W, H = 1100, 740


def wait(ms):
    t = QTimer(); t.setSingleShot(True); ev = QEventLoop(); t.timeout.connect(ev.quit); t.start(ms); ev.exec()


def png_bytes(img: QImage) -> bytes:
    ba = QByteArray(); b = QBuffer(ba); b.open(QIODevice.WriteOnly); img.save(b, "PNG")
    return bytes(ba)


def demo_image(w, h, c1, c2, label):
    img = QImage(w, h, QImage.Format_ARGB32)
    p = QPainter(img); p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, w, h); g.setColorAt(0, QColor(c1)); g.setColorAt(1, QColor(c2))
    p.fillRect(img.rect(), g)
    p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 40))
    p.drawEllipse(int(w * .55), int(h * .1), int(w * .5), int(w * .5))
    p.drawEllipse(int(-w * .1), int(h * .55), int(w * .35), int(w * .35))
    p.setPen(QColor("white")); f = QFont("Segoe UI", max(10, h // 9)); f.setBold(True); p.setFont(f)
    p.drawText(QRectF(0, 0, w, h), Qt.AlignCenter, label)
    p.end()
    return img


tmp = Path(tempfile.mkdtemp(prefix="demo_"))
s = Settings(tmp / "settings.json"); s.set("language", "tr")
st = Storage(tmp / "clips.db", s)
base = datetime.now()
ts = lambda m: (base - timedelta(minutes=m)).strftime("%Y-%m-%d %H:%M:%S")
clips = [
    ("img", demo_image(640, 360, "#6366f1", "#ec4899", "Tasarım"), "figma.exe"),
    ("txt", "https://github.com/Taxperia/TaxClip/releases/latest", "chrome.exe"),
    ("txt", "#7C3AED", "figma.exe"),
    ("txt", '{\n  "name": "TaxClip",\n  "version": "1.2.5",\n  "platform": "windows"\n}', "code.exe"),
    ("img", demo_image(640, 400, "#0ea5e9", "#22c55e", "Ekran görüntüsü"), "screenclippi.exe"),
    ("txt", "def selamla(isim: str) -> str:\n    return f\"Merhaba, {isim}!\"", "code.exe"),
    ("txt", "Toplantı perşembe 14:00'e alındı — 4. çeyrek rakamlarını getir.", "outlook.exe"),
    ("txt", "git commit -m \"Hızlı yapıştır eklendi\"", "WindowsTerminal.exe"),
    ("txt", "destek@ornek.com", "outlook.exe"),
    ("img", demo_image(640, 360, "#f97316", "#facc15", "Afiş"), "photoshop.exe"),
    ("txt", "Pijamalı hasta yağız şoföre çabucak güvendi.", "notepad.exe"),
    ("txt", "SELECT id, title FROM clips WHERE pinned = 1 ORDER BY created_at DESC;", "code.exe"),
]
n = len(clips)
for i, (kind, val, src) in enumerate(reversed(clips)):
    m = (n - i) * 3
    if kind == "img":
        st.add_item(ClipItemType.IMAGE, None, png_bytes(val), None, ts(m), source_app=src)
    else:
        st.add_item(ClipItemType.TEXT, val, None, None, ts(m), source_app=src)
for r in [dict(r) for r in st.list_items(limit=50, sort="newest")]:
    if r.get("text_content") in ("#7C3AED", "git commit -m \"Hızlı yapıştır eklendi\""):
        st.set_favorite(r["id"], True)
st.add_note("Sürüm kontrol listesi\n\n- Kurulum dosyasını derle\n- Ekran görüntülerini güncelle\n- Sürüm notlarını yayınla", ts(30))
st.add_note("Fikirler: metin dönüştürücüler, değişkenli snippet'ler, bölgeden OCR.", ts(80))
st.add_note("Market: kahve, yulaf sütü, muz", ts(200))
st.add_reminder("Ekip toplantısı", "Ana salonda günlük toplantı", (base + timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S"), "daily", ts(10))
st.add_reminder("Alan adını yenile", "miyotu.com süresi doluyor", (base + timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S"), "none", ts(20))
st.add_reminder("Pano veritabanını yedekle", "", (base + timedelta(days=7)).strftime("%Y-%m-%d %H:%M:%S"), "weekly", ts(40))
st.add_snippet("Debounce", "function debounce(fn, ms) {\n  let t;\n  return (...a) => {\n    clearTimeout(t);\n    t = setTimeout(() => fn(...a), ms);\n  };\n}", "javascript", "utils", ts(15))
st.add_snippet("JSON dosyası oku", "import json\n\nwith open('data.json', encoding='utf-8') as f:\n    data = json.load(f)", "python", "io", ts(25))
st.add_snippet("Flex ortalama", ".center {\n  display: flex;\n  align-items: center;\n  justify-content: center;\n}", "css", "layout", ts(35))
lid = st.create_todo_list("Yayın haftası")
for t in ("Tanıtım videosu çek", "README'yi yaz", "v1.2.5'i yayınla", "Sosyal medyada paylaş"):
    st.add_todo(lid, t)
lid2 = st.create_todo_list("Kişisel")
for t in ("18:00 spor", "Annemi ara"):
    st.add_todo(lid2, t)
st.add_drawing(base64.b64encode(png_bytes(demo_image(480, 320, "#111827", "#374151", "Taslak"))).decode(), "Wireframe")

from clipstack.ui.main_window import HistoryWindow


def make_window(theme):
    s.set("theme", theme)
    theme_manager.apply(theme)
    w = HistoryWindow(st, s)
    try:
        w.prepare_for_show()
    except Exception:
        pass
    w.resize(W, H); w.show(); wait(200)
    return w


def nav(w, key, ms=1400):
    w._on_sidebar_nav(key); wait(ms)
    w.resize(W + 1, H); wait(60); w.resize(W, H); wait(250)


def save(widget, name):
    widget.grab().save(str(OUT / name)); print("saved", name)


# --- Koyu tema: bölümler
w = make_window("dark")
nav(w, "all"); save(w, "main_dark.png")
for key in ("notes", "reminders", "snippets", "todos", "fav", "image"):
    nav(w, key); save(w, f"sec_{key}.png")
nav(w, "all")
w.chip_bar._set_view("list"); wait(900); save(w, "list_dark.png")
w.chip_bar._set_view("grid"); wait(600)

# Arama
w.search.setText("json"); wait(1200); save(w, "search_dark.png")
w.search.setText(""); wait(900)

# Hızlı yapıştır seçici ve döngü
from clipstack.ui.quick_paste_popup import QuickPastePopup
items = [dict(r) for r in st.list_items(limit=20, sort="newest")]
pop = QuickPastePopup()
pop.show_picker(items, 6, lambda r: False, QPoint(300, 200)); wait(400)
for i in range(6):
    pop.set_current_index(i); wait(120); save(pop, f"picker_{i}.png")
pop.hide(); wait(100)
pop2 = QuickPastePopup()
pop2.show_cycle(items, 5, lambda r: False, QPoint(300, 200), "Ctrl+Alt+V"); wait(400)
for i in range(5):
    pop2.set_current_index(i); wait(120); save(pop2, f"cycle_{i}.png")
pop2.hide()

# Önizleme
from clipstack.ui.item_preview_dialog import ItemPreviewDialog
json_row = next(r for r in st.list_items(limit=50, sort="newest") if (dict(r).get("text_content") or "").startswith("{"))
pv = ItemPreviewDialog(json_row, w, settings=s); pv.resize(720, 520); pv.show(); wait(500); save(pv, "preview_dark.png"); pv.close()

# Hatırlatma popup'ı
from clipstack.ui.reminder_notification import ReminderNotificationDialog
rem = [r for r in st.list_reminders()][0]
rp = ReminderNotificationDialog(dict(rem), s, w, position="center", animation="none"); rp.show(); wait(500)
save(rp, "reminder_popup.png"); rp.close()

# Ayarlar
from clipstack.ui.settings_dialog import SettingsDialog
for page, name in ((0, "settings_general.png"), (1, "settings_appearance.png"), (2, "settings_behavior.png")):
    dlg = SettingsDialog(s, w); dlg.resize(980, 700); dlg.show(); wait(300)
    dlg._nav_buttons[page].click(); wait(400); save(dlg, name); dlg.close(); wait(100)
w.close(); wait(100)

# --- Temalar
for theme in ("default", "graphite", "black", "light", "purple", "cyberpunk", "sunset", "matrix",
              "midnight", "forest", "espresso", "wine", "lavender", "glacier", "sand", "mint", "rose"):
    try:
        w = make_window(theme); nav(w, "all", 1200)
        w.grab().save(str(OUT / "themes" / f"{theme}.png")); print("theme", theme)
        w.close(); wait(80)
    except Exception as e:
        print("theme FAIL", theme, e)

# Açık temada bölümler
w = make_window("light")
nav(w, "all"); save(w, "main_light.png")
nav(w, "snippets"); save(w, "sec_snippets_light.png")
w.close()
print("DONE")
