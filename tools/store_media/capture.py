"""Microsoft Store görselleri için 2.5x ekran görüntüleri (offscreen, pencere açmaz, demo verisi).

python tools/store_media/capture.py . <shots> [tr|en]
"""
import base64, math, os, random, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_SCALE_FACTOR"] = "2.5"
proj, outs = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
sys.path.insert(0, proj); os.chdir(proj)
from datetime import datetime, timedelta
from pathlib import Path
from PySide6.QtCore import QBuffer, QByteArray, QEventLoop, QIODevice, QPoint, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QLinearGradient, QPainter, QPolygonF, QRadialGradient
from PySide6.QtWidgets import QApplication

app = QApplication([])
for f in ("segoeui", "segoeuib", "seguisb", "consola", "consolab", "seguiemj", "seguisym"):
    QFontDatabase.addApplicationFont(f"C:/Windows/Fonts/{f}.ttf")
app.setFont(QFont("Segoe UI", 9))
from clipstack.i18n import i18n
LANG = sys.argv[3] if len(sys.argv) > 3 else "tr"
EN = LANG == "en"
i18n.load_language(LANG)
from clipstack.settings import Settings
from clipstack.storage import ClipItemType, Storage
from clipstack.theme_manager import theme_manager

OUT = Path(outs); (OUT / "themes").mkdir(parents=True, exist_ok=True)
W, H = 1100, 744


def wait(ms):
    ev = QEventLoop(); QTimer.singleShot(ms, ev.quit); ev.exec()


def png(img):
    ba = QByteArray(); b = QBuffer(ba); b.open(QIODevice.WriteOnly); img.save(b, "PNG"); return bytes(ba)


def landscape(sky1, sky2, sun, hills, seed, w=1280, h=720):
    """Katmanlı dağ manzarası: telifsiz, tamamen çizim."""
    rnd = random.Random(seed)
    img = QImage(w, h, QImage.Format_ARGB32); p = QPainter(img); p.setRenderHint(QPainter.Antialiasing)
    g = QLinearGradient(0, 0, 0, h); g.setColorAt(0, QColor(sky1)); g.setColorAt(.75, QColor(sky2)); p.fillRect(img.rect(), g)
    c = QPointF(w * rnd.uniform(.3, .7), h * .38); r = QRadialGradient(c, h * .5)
    s = QColor(sun); s.setAlpha(150); r.setColorAt(0, s); s.setAlpha(0); r.setColorAt(1, s); p.fillRect(img.rect(), r)
    p.setPen(Qt.NoPen); p.setBrush(QColor(sun)); p.drawEllipse(c, h * .09, h * .09)
    for k, col in enumerate(hills):
        base = h * (.52 + .13 * k); a = [rnd.uniform(0, 6.28) for _ in range(3)]
        pts = [QPointF(0, h)]
        for x in range(0, w + 9, 8):
            t = x / w * 6.28
            pts.append(QPointF(x, base - h * (.09 * math.sin(t * 1.1 + a[0]) + .04 * math.sin(t * 2.7 + a[1]) + .012 * math.sin(t * 7 + a[2]))))
        pts.append(QPointF(w, h)); p.setBrush(QColor(col)); p.drawPolygon(QPolygonF(pts))
    p.end(); return img


s = Settings(Path(tempfile.mkdtemp(prefix="store_")) / "settings.json"); s.set("language", LANG)
st = Storage(s.path.parent / "clips.db", s)
now = datetime.now()
ts = lambda m: (now - timedelta(minutes=m)).strftime("%Y-%m-%d %H:%M:%S")
at = lambda d, hh, mm: (now + timedelta(days=d)).replace(hour=hh, minute=mm, second=0).strftime("%Y-%m-%d %H:%M:%S")

dusk = landscape("#312e81", "#fb7185", "#fde68a", ["#7c3aed", "#4c1d95", "#1e1b4b"], 4)
lake = landscape("#0ea5e9", "#d9f99d", "#ffffff", ["#34d399", "#059669", "#064e3b"], 9)
dawn = landscape("#f97316", "#fef3c7", "#fffbeb", ["#fb923c", "#c2410c", "#7c2d12"], 15)
clips = [
    (dusk, "photos.exe"),
    ("https://learn.microsoft.com/windows", "msedge.exe"),
    ("#10B981", "paint.exe"),
    ("Toplantı perşembe 14:00'e alındı. Sunumun son halini çarşamba akşamına kadar paylaşalım.", "outlook.exe"),
    (lake, "snippingtool.exe"),
    ('{\n  "tema": "koyu",\n  "dil": "tr",\n  "otomatik": true\n}', "code.exe"),
    ("Alışveriş: kahve, yulaf sütü, muz, tam buğday ekmeği", "notepad.exe"),
    (dawn, "photos.exe"),
    ("merhaba@example.com", "outlook.exe"),
    ("Kitap önerisi: Saatleri Ayarlama Enstitüsü", "notepad.exe"),
    ("SELECT ad, sehir FROM musteri ORDER BY ad", "code.exe"),
    ("Kargo takip bağlantısını akşam kontrol et", "notepad.exe"),
]
if EN:
    clips = [
        (dusk, "photos.exe"),
        ("https://learn.microsoft.com/windows", "msedge.exe"),
        ("#10B981", "paint.exe"),
        ("The meeting moved to Thursday at 2 PM. Please share the final slides by Wednesday evening.", "outlook.exe"),
        (lake, "snippingtool.exe"),
        ('{\n  "theme": "dark",\n  "lang": "en",\n  "auto": true\n}', "code.exe"),
        ("Groceries: coffee, oat milk, bananas, whole wheat bread", "notepad.exe"),
        (dawn, "photos.exe"),
        ("hello@example.com", "outlook.exe"),
        ("Book to read: The Time Machine", "notepad.exe"),
        ("SELECT name, city FROM customers ORDER BY name", "code.exe"),
        ("Check the parcel tracking link tonight", "notepad.exe"),
    ]
for i, (v, src) in reversed(list(enumerate(clips))):
    m = 2 + i * 4
    if isinstance(v, QImage):
        st.add_item(ClipItemType.IMAGE, None, png(v), None, ts(m), source_app=src)
    else:
        st.add_item(ClipItemType.TEXT, v, None, None, ts(m), source_app=src)
rows = lambda: [dict(r) for r in st.list_items(limit=50, sort="newest")]
for r in rows():
    if (r.get("text_content") or "")[:7] in ("#10B981", "Alışver", "Groceri"):
        st.set_favorite(r["id"], True)
NOTES = (
    "Hafta sonu planı\n\n- Sahilde yürüyüş\n- Fotoğrafları düzenle\n- Akşam yemeği 19:30",
    "Sunum fikirleri\n\nKısa bir hikâyeyle başla, üç ana başlıkla devam et, tek cümleyle bitir.",
    "Okuma listesi\n\n- Tutunamayanlar\n- Kürk Mantolu Madonna\n- İnce Memed",
    "Tarif: mercimek çorbası\n\n1 su bardağı mercimek, 1 soğan, 1 havuç, 6 bardak su",
    "Ev için ölçüler\n\nRaf 120 cm, masa 160 x 80 cm, perde 240 cm",
    "İspanyolca pratik\n\nHer gün 15 dakika, hafta sonu bir film",
    "Proje notu\n\nYeni tasarımda boşlukları artır, renk sayısını azalt.",
    "Hediye fikirleri\n\nDefter, bitki, konser bileti",
    "Seyahat\n\nPasaport, şarj aleti, yedek gözlük")
REMINDERS = (
    ("Ekip toplantısı", "Haftalık planlama, toplantı odası 2", at(1, 10, 0), "weekly"),
    ("Su iç", "Kısa bir mola ver", at(1, 11, 30), "daily"),
    ("Sunumu gönder", "Son hali e-postayla paylaş", at(1, 17, 0), "none"),
    ("Diş hekimi randevusu", "Yarım saat önce çık", at(3, 15, 30), "none"),
    ("Çiçekleri sula", "Salon ve balkon", at(4, 9, 0), "weekly"),
    ("Fotoğrafları yedekle", "Harici diske kopyala", at(6, 20, 0), "monthly"))
SNIPPETS = (
    ("Ortala", ".kart {\n  display: grid;\n  place-items: center;\n}", "css", "düzen"),
    ("JSON oku", "import json\n\nwith open('ayar.json', encoding='utf-8') as f:\n    ayar = json.load(f)", "python", "dosya"),
    ("Gecikmeli çağrı", "const debounce = (fn, ms) => {\n  let t;\n  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };\n};", "javascript", "araç"))
LISTS = (
    ("Taşınma", ("Kolileri etiketle", "Nakliye saatini onayla", "Adres değişikliği", "Anahtarları teslim et")),
    ("Bu hafta", ("Sunumu bitir", "Faturaları öde", "Spor: salı ve perşembe")),
    ("Market", ("Kahve", "Yulaf sütü", "Muz", "Ekmek")))
DRAWING, QUERY = "Manzara", "sunum"
if EN:
    NOTES = (
        "Weekend plan\n\n- Walk by the sea\n- Sort the photos\n- Dinner at 7:30",
        "Talk ideas\n\nOpen with a short story, make three points, close with one sentence.",
        "Reading list\n\n- The Time Machine\n- Emma\n- Walden",
        "Recipe: lentil soup\n\n1 cup lentils, 1 onion, 1 carrot, 6 cups water",
        "Home measurements\n\nShelf 120 cm, desk 160 x 80 cm, curtain 240 cm",
        "Spanish practice\n\n15 minutes a day, one film on weekends",
        "Project note\n\nMore white space in the new design, fewer colors.",
        "Gift ideas\n\nNotebook, plant, concert ticket",
        "Travel\n\nPassport, charger, spare glasses")
    REMINDERS = tuple((t, d, *rest) for (t, d), (_, _, *rest) in zip((
        ("Team meeting", "Weekly planning, meeting room 2"), ("Drink water", "Take a short break"),
        ("Send the slides", "Share the final version by email"), ("Dentist appointment", "Leave half an hour early"),
        ("Water the plants", "Living room and balcony"), ("Back up photos", "Copy to the external drive")), REMINDERS))
    SNIPPETS = (("Center", ".card {\n  display: grid;\n  place-items: center;\n}", "css", "layout"),
                ("Read JSON", "import json\n\nwith open('config.json', encoding='utf-8') as f:\n    config = json.load(f)", "python", "files"))
    LISTS = (("Moving day", ("Label the boxes", "Confirm the van", "Change address", "Hand over the keys")),
             ("This week", ("Finish the slides", "Pay the bills", "Gym: Tuesday and Thursday")),
             ("Groceries", ("Coffee", "Oat milk", "Bananas", "Bread")))
    DRAWING, QUERY = "Landscape", "slides"
for i, n in enumerate(NOTES):
    st.add_note(n, ts(10 + i * 30))
for t, d, when, rep in REMINDERS:
    st.add_reminder(t, d, when, rep, ts(10))
for t, code, lang, tag in SNIPPETS:
    st.add_snippet(t, code, lang, tag, ts(20))
for name, todos in LISTS:
    lid = st.create_todo_list(name)
    for x in todos:
        st.add_todo(lid, x)
st.add_drawing(base64.b64encode(png(dusk.scaledToWidth(640, Qt.SmoothTransformation))).decode(), DRAWING)

from clipstack.ui.main_window import HistoryWindow


def window(theme):
    s.set("theme", theme); theme_manager.apply(theme)
    w = HistoryWindow(st, s)
    try: w.prepare_for_show()
    except Exception: pass
    w.resize(W, H); w.show(); wait(200); return w


def nav(w, key):
    w._on_sidebar_nav(key); wait(1300); w.resize(W + 1, H); wait(60); w.resize(W, H); wait(300)


def save(x, name):
    x.grab().save(str(OUT / name)); print("saved", name, flush=True)


w = window("dark")
for key in ("all", "notes", "reminders", "todos"):
    nav(w, key); save(w, f"{key}.png")
w.chip_bar._set_view("list"); nav(w, "snippets"); save(w, "snippets.png")
nav(w, "all"); save(w, "list.png"); w.chip_bar._set_view("grid"); wait(500)
w.search.setText(QUERY); wait(1500); save(w, "search.png"); w.search.setText(""); wait(900)

from clipstack.ui.quick_paste_popup import QuickPastePopup
for mode, n in (("picker", 6), ("cycle", 5)):
    pop = QuickPastePopup()
    if mode == "picker": pop.show_picker(rows(), n, lambda r: False, QPoint(200, 100))
    else: pop.show_cycle(rows(), n, lambda r: False, QPoint(200, 100), "Ctrl+Alt+V")
    wait(400)
    for i in range(n):
        pop.set_current_index(i); wait(120); save(pop, f"{mode}_{i}.png")
    pop.hide()

from clipstack.ui.item_preview_dialog import ItemPreviewDialog
img_row = next(r for r in st.list_items(limit=50, sort="newest") if dict(r).get("image_blob") or int(dict(r)["item_type"]) == int(ClipItemType.IMAGE))
pv = ItemPreviewDialog(img_row, w, settings=s); pv.resize(820, 600); pv.show(); wait(700); save(pv, "preview.png"); pv.close()
from clipstack.ui.reminder_notification import ReminderNotificationDialog
rem = next(dict(r) for r in st.list_reminders() if dict(r)["title"] == REMINDERS[0][0])
rp = ReminderNotificationDialog(rem, s, w, position="center", animation="none"); rp.show(); wait(500)
from PySide6.QtWidgets import QLabel
for lb in rp.findChildren(QLabel):  # çekim saati yerine hatırlatmanın kendi saati
    if "  ·  " in lb.text(): lb.setText(lb.text().split("  ·  ")[0] + "  ·  10:00")
wait(50); save(rp, "reminder_popup.png"); rp.close()
from clipstack.ui.settings_dialog import SettingsDialog
d = SettingsDialog(s, w); d.resize(980, 700); d.show(); wait(300); d._nav_buttons[1].click(); wait(600); save(d, "settings.png"); d.close()
w.close()
for t in ("default", "graphite", "light", "purple", "cyberpunk", "sunset", "matrix", "forest", "glacier", "mint", "rose", "sand"):
    w = window(t); nav(w, "all"); save(w, f"themes/{t}.png"); w.close(); wait(60)
print("DONE", flush=True)
os._exit(0)
