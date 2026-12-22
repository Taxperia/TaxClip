# TaxClip Microsoft Store başvurusu

## Ürün bilgileri

| Alan | Taslak |
| --- | --- |
| Ürün adı | TaxClip |
| Ürün türü | MSIX masaüstü uygulaması |
| Önerilen kategori | Üretkenlik |
| Önerilen fiyat | Ücretsiz |
| Diller | Türkçe ve İngilizce |
| Paket mimarisi | x64 |
| En düşük Windows sürümü | Windows 10 sürüm 2004 (19041) |
| Gizlilik politikası | [Türkçe](https://taxclip-privacy.astralarena17.chatgpt.site/) · [English](https://taxclip-privacy.astralarena17.chatgpt.site/privacy-en.html) |
| Destek | [TaxClip Issues](https://github.com/Taxperia/TaxClip/issues) |
| Web sitesi | [Miyotu](https://miyotu.com/) |

## Türkçe mağaza açıklaması

TaxClip, Windows için bir pano geçmişi ve üretkenlik uygulamasıdır. Kopyaladığınız metinleri, görselleri ve dosya başvurularını arayabilir, önemli öğeleri sabitleyebilir ve genel klavye kısayollarıyla yeniden yapıştırabilirsiniz. Notlar, hatırlatmalar, kod parçaları, yapılacaklar ve çizimler aynı uygulamadan yönetilir.

Pano geçmişi ilk açılıştan itibaren yalnızca bu cihaza kaydedilir; sistem tepsisinden istediğiniz an duraklatabilirsiniz. Gizli Pano kaydı geçici olarak durdurur. İsteğe bağlı şifreleme pano veritabanını korur. Ekran görüntüsü araçları uygulamada bulunur. Video kaydı ve Anında Tekrar için uyumlu bir FFmpeg kurulumu, OCR için Tesseract gerekir. Google Drive yedekleme isteğe bağlıdır ve Google hesabı ile uygun OAuth yapılandırması gerektirir.

Arama terimleri

- pano geçmişi
- kopyala yapıştır
- hızlı yapıştır
- notlar
- hatırlatıcı

## English Store description

TaxClip brings clipboard history and productivity tools together on Windows. Search copied text, images and file references, pin important items, and paste them again using global keyboard shortcuts. Keep notes, reminders, code snippets, to-do lists and drawings in the same app.

Clipboard history is recorded on this device from the first launch, and you can pause it from the tray at any time. Secret Clipboard pauses recording temporarily, and optional encryption protects the clipboard database. Screenshot tools are built in. Video recording and Instant Replay require a compatible FFmpeg installation, and OCR requires Tesseract. Optional Google Drive backups require a Google account and compatible OAuth configuration.

Search terms

- clipboard history
- clipboard manager
- quick paste
- notes
- reminders

## Mağaza görselleri

- [Pano geçmişi](../../release/msix-store-assets/list-view.png)
- [Uygulama bölümleri](../../release/msix-store-assets/sections.png)
- [Görünüm ayarları](../../release/msix-store-assets/settings-appearance.png)
- [300 × 300 mağaza simgesi](../../release/msix-store-assets/TaxClip-store-icon-300.png)

## Certification notes

TaxClip is a packaged Win32 desktop app. The `runFullTrust` capability allows its existing PySide6 process to use the Windows tray, clipboard and global keyboard shortcuts. Windows startup is opt-in. The Microsoft Store package uses Store-managed updates.

No account is needed for clipboard history, notes, screenshots or other local workflows. To test clipboard history, launch TaxClip from Start, copy sample text, and open TaxClip from its tray icon. Verify that the sample appears, then pause recording from the tray. When compatible FFmpeg is available, open Video to start or stop a screen recording. Microphone capture is off by default.

## Başvuru paketini oluşturma

Windows SDK ve Python 3.12 x64 ile proje kökünden çalıştırın. İlk komut bağımlılıkları kurar. İkinci komuta Partner Center'daki **Product identity** ekranının üç değerini olduğu gibi girin.

```powershell
python -m pip install -r installer/msix/requirements.txt
python tools/build_msix.py --identity-name "<Package/Identity/Name>" --publisher "<Package/Identity/Publisher>" --publisher-display-name "<Package/Properties/PublisherDisplayName>"
```

Çıktı, `release/TaxClip-1.2.6.0-x64.msix` dosyasıdır. Kimlik değerleri verilmediğinde betik `-dev.msix` uzantılı geliştirme paketini üretir. Mağaza başvurusu için Store kimliğine göre oluşturulan paketi **Packages** bölümüne yükleyin, açıklamaları ve görselleri **Store listings** bölümüne ekleyin ve yaş derecelendirmesi anketini doldurun. [Microsoft Store başvuru rehberi](https://learn.microsoft.com/en-us/windows/apps/publish/publish-your-app/msix/create-app-submission)
