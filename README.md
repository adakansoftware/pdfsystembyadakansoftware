# Adakan Software — PDF Teklif Oluşturucu

Müşterilere fiyat teklifi PDF'i üreten tek dosyalık Python aracı (Tkinter GUI + ReportLab).

## Çalıştırma

```bash
pip install -r requirements.txt
python adakan_pdf_teklif.py
```

GUI açmadan örnek PDF:

```bash
python adakan_pdf_teklif.py --demo-output ornek.pdf
```

## Özellikler

- **Hazır paket şablonları** — adakansoftware.com fiyat sayfalarındaki 9 paket (Web / Logo / Yazılım ürünleri) + "Özel"
- **JSON kaydet / yükle** — form verisi `teklif_gecmisi/` klasörüne otomatik kaydedilir; "Geçmiş" penceresinden geri yüklenebilir
- **Kalem kalem fiyat tablosu** — "Fiyat Kalemleri" alanına her satıra `Açıklama | Tutar` yazın
- **Dinamik sayfa sayısı** — uzun kapsam listesi 2. sayfaya sığmazsa devam sayfaları otomatik eklenir (`Sayfa X / N`)
- **Dinamik dosya adı** — PDF adı müşteri + paket türüne göre önerilir
- **İletişim bilgisi** — footer'da e-posta + WhatsApp
- **Türkçe font garantisi** — sistem TTF fontları Türkçe karakter kapsamı için doğrulanır
- **SVG logo** — svglib kuruluysa desteklenir; değilse seçimde uyarı verilir

## Logo ve marka fontu

`adakan_pdf_teklif.py` yanına koyarsanız otomatik bulunur:

- Logo: `adakansoftware png.png`, `adakansoftware.png` veya `logo.png`
- Marka fontu: `AquireBold-8Ma60.otf`, `Aquire-BW0ox.otf`, `AquireLight-YzE0o.otf`

## Exe derleme

```bash
pip install pyinstaller
pyinstaller --onefile --windowed adakan_pdf_teklif.py
```

Çıktı: `dist/adakan_pdf_teklif.exe`
