from __future__ import annotations

import argparse
import json
import re
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk
from reportlab.graphics import renderPDF
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import KeepInFrame, Paragraph

PAGE_W, PAGE_H = A4
MARGIN = 40
APP_DIR = Path(__file__).resolve().parent if "__file__" in globals() else Path.cwd()
HISTORY_DIR = APP_DIR / "teklif_gecmisi"
CONTACT_LINE = "info@adakansoftware.com  •  WhatsApp +90 539 941 65 21"
TURKISH_TEST_TEXT = "AaBb ğĞ ıİ şŞ çÇ öÖ üÜ"

try:
    from svglib.svglib import svg2rlg
except Exception:  # pragma: no cover
    svg2rlg = None


@dataclass
class ProposalData:
    brand_name: str
    client_name: str
    proposal_date: str
    doc_type: str
    package_name: str
    timeline: str
    price: str
    validity: str
    headline: str
    summary: str
    scope: str
    why_us: str
    process: str
    cta: str
    accent_hex: str
    logo_scale: str
    wordmark_scale: str
    page1_left_title: str
    page1_right_title: str
    page2_left_title: str
    page2_why_title: str
    page2_process_title: str
    page2_next_title: str
    logo_path: str = ""
    brand_font_path: str = ""
    show_wordmark: bool = True
    show_doc_type_tag: bool = True
    price_lines: str = ""

    # ---------- JSON kaydet / yükle ----------

    def to_json_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_json_dict(cls, payload: dict) -> "ProposalData":
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in payload.items() if k in known})


# ---------- Color / font helpers ----------

def normalize_hex(value: str) -> str:
    value = (value or "").strip().lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    if len(value) != 6:
        return "2563EB"
    try:
        int(value, 16)
    except ValueError:
        return "2563EB"
    return value.upper()


def hex_color(value: str) -> colors.Color:
    return colors.HexColor(f"#{normalize_hex(value)}")


def mix(c1: colors.Color, c2: colors.Color, ratio: float) -> colors.Color:
    ratio = max(0.0, min(1.0, ratio))
    return colors.Color(
        c1.red * (1 - ratio) + c2.red * ratio,
        c1.green * (1 - ratio) + c2.green * ratio,
        c1.blue * (1 - ratio) + c2.blue * ratio,
    )


def parse_percent(value: str, default: float = 100.0, min_value: float = 55.0, max_value: float = 260.0) -> float:
    try:
        parsed = float(str(value).replace(",", ".").strip())
    except Exception:
        parsed = default
    parsed = max(min_value, min(max_value, parsed))
    return parsed / 100.0


def _font_covers_turkish(font_name: str) -> bool:
    try:
        font = pdfmetrics.getFont(font_name)
        char_to_glyph = getattr(font.face, "charToGlyph", None)
        if not char_to_glyph:
            return True
        return all(ord(ch) in char_to_glyph for ch in TURKISH_TEST_TEXT if not ch.isspace())
    except Exception:
        return True


def register_font_safe(font_name: str, font_path: str, require_turkish: bool = False) -> Optional[str]:
    if not font_path:
        return None
    path = Path(font_path)
    if not path.exists():
        return None
    registered = set(pdfmetrics.getRegisteredFontNames())
    if font_name in registered:
        return font_name
    try:
        pdfmetrics.registerFont(TTFont(font_name, str(path)))
    except Exception:
        return None
    if require_turkish and not _font_covers_turkish(font_name):
        return None
    return font_name


def register_ui_fonts() -> Tuple[str, str]:
    regular_candidates = [
        Path("C:/Windows/Fonts/segoeui.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/calibri.ttf"),
        Path("C:/Windows/Fonts/tahoma.ttf"),
        Path("C:/Windows/Fonts/verdana.ttf"),
        APP_DIR / "DejaVuSans.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf"),
        Path.home() / "Library/Fonts/Arial.ttf",
        Path("/System/Library/Fonts/Supplemental/Arial.ttf"),
    ]
    bold_candidates = [
        Path("C:/Windows/Fonts/segoeuib.ttf"),
        Path("C:/Windows/Fonts/arialbd.ttf"),
        Path("C:/Windows/Fonts/calibrib.ttf"),
        Path("C:/Windows/Fonts/tahomabd.ttf"),
        Path("C:/Windows/Fonts/verdanab.ttf"),
        APP_DIR / "DejaVuSans-Bold.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"),
        Path.home() / "Library/Fonts/Arial Bold.ttf",
        Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
    ]

    regular_name = "Helvetica"
    bold_name = "Helvetica-Bold"

    for candidate in regular_candidates:
        registered = register_font_safe("UIRegular", str(candidate), require_turkish=True)
        if registered:
            regular_name = registered
            break
    for candidate in bold_candidates:
        registered = register_font_safe("UIBold", str(candidate), require_turkish=True)
        if registered:
            bold_name = registered
            break
    if regular_name == "Helvetica" or bold_name == "Helvetica-Bold":
        print("UYARI: Turkce karakter destekli TTF font bulunamadi; PDF'te Turkce karakterler bozuk gorunebilir.")
    return regular_name, bold_name


FONT_REGULAR, FONT_BOLD = register_ui_fonts()


def find_default_brand_font() -> str:
    preferred = [
        APP_DIR / "AquireBold-8Ma60.otf",
        APP_DIR / "Aquire-BW0ox.otf",
        APP_DIR / "AquireLight-YzE0o.otf",
        Path("/mnt/data/AquireBold-8Ma60.otf"),
        Path("/mnt/data/Aquire-BW0ox.otf"),
        Path("/mnt/data/AquireLight-YzE0o.otf"),
    ]
    for path in preferred:
        if path.exists():
            return str(path)
    return ""


DEFAULT_BRAND_FONT_PATH = find_default_brand_font()
BRAND_FONT_NAME = register_font_safe("BrandAquire", DEFAULT_BRAND_FONT_PATH) or FONT_BOLD


def find_default_logo() -> str:
    preferred = [
        APP_DIR / "adakansoftware png.png",
        APP_DIR / "adakansoftware.png",
        APP_DIR / "logo.png",
        Path("/mnt/data/adakansoftware png.png"),
        Path("/mnt/data/adakansoftware.png"),
    ]
    for path in preferred:
        if path.exists():
            return str(path)
    return ""


DEFAULT_LOGO_PATH = find_default_logo()


# ---------- Text / layout helpers ----------

def styles(accent: colors.Color, brand_font_name: str) -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    slate = colors.HexColor("#0F172A")
    muted = colors.HexColor("#475569")
    cool = colors.HexColor("#64748B")
    return {
        "wordmark": ParagraphStyle(
            "Wordmark",
            parent=base["Normal"],
            fontName=brand_font_name,
            fontSize=18,
            leading=21,
            alignment=TA_CENTER,
            textColor=colors.HexColor("#0B1220"),
        ),
        "hero_tag": ParagraphStyle(
            "HeroTag",
            parent=base["Normal"],
            fontName=FONT_BOLD,
            fontSize=8.5,
            leading=10,
            alignment=TA_CENTER,
            textColor=accent,
        ),
        "title": ParagraphStyle(
            "Title",
            parent=base["Normal"],
            fontName=FONT_BOLD,
            fontSize=21,
            leading=25,
            alignment=TA_CENTER,
            textColor=slate,
        ),
        "sub": ParagraphStyle(
            "Sub",
            parent=base["Normal"],
            fontName=FONT_REGULAR,
            fontSize=9.5,
            leading=14,
            alignment=TA_CENTER,
            textColor=muted,
        ),
        "section": ParagraphStyle(
            "Section",
            parent=base["Normal"],
            fontName=FONT_BOLD,
            fontSize=12,
            leading=14,
            alignment=TA_LEFT,
            textColor=slate,
        ),
        "body": ParagraphStyle(
            "Body",
            parent=base["Normal"],
            fontName=FONT_REGULAR,
            fontSize=9.8,
            leading=14,
            alignment=TA_LEFT,
            textColor=muted,
        ),
        "body_tight": ParagraphStyle(
            "BodyTight",
            parent=base["Normal"],
            fontName=FONT_REGULAR,
            fontSize=9.2,
            leading=13,
            alignment=TA_LEFT,
            textColor=muted,
        ),
        "bullet": ParagraphStyle(
            "Bullet",
            parent=base["Normal"],
            fontName=FONT_REGULAR,
            fontSize=9.6,
            leading=13.4,
            alignment=TA_LEFT,
            textColor=colors.HexColor("#1E293B"),
            leftIndent=12,
            bulletIndent=0,
        ),
        "label": ParagraphStyle(
            "Label",
            parent=base["Normal"],
            fontName=FONT_BOLD,
            fontSize=7.3,
            leading=9,
            alignment=TA_LEFT,
            textColor=cool,
        ),
        "value": ParagraphStyle(
            "Value",
            parent=base["Normal"],
            fontName=FONT_BOLD,
            fontSize=10.3,
            leading=12.4,
            alignment=TA_LEFT,
            textColor=slate,
        ),
        "label_card": ParagraphStyle(
            "LabelCard",
            parent=base["Normal"],
            fontName=FONT_BOLD,
            fontSize=7.1,
            leading=8.2,
            alignment=TA_CENTER,
            textColor=cool,
        ),
        "value_card": ParagraphStyle(
            "ValueCard",
            parent=base["Normal"],
            fontName=FONT_BOLD,
            fontSize=10.0,
            leading=11.8,
            alignment=TA_CENTER,
            textColor=slate,
        ),
        "mini": ParagraphStyle(
            "Mini",
            parent=base["Normal"],
            fontName=FONT_REGULAR,
            fontSize=8,
            leading=10,
            alignment=TA_CENTER,
            textColor=cool,
        ),
        "accent_tag": ParagraphStyle(
            "AccentTag",
            parent=base["Normal"],
            fontName=FONT_BOLD,
            fontSize=8,
            leading=10,
            alignment=TA_CENTER,
            textColor=accent,
        ),
    }


def paragraph_text(text: str) -> str:
    lines = [line.strip() for line in (text or "").splitlines()]
    cleaned: list[str] = []
    for line in lines:
        if not line:
            cleaned.append("<br/>")
            continue
        line = (
            line.replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;")
        )
        cleaned.append(line)
    return "<br/>".join(cleaned)


def bullet_paragraphs(text: str, style: ParagraphStyle) -> list[Paragraph]:
    items = [line.strip(" -•\t") for line in (text or "").splitlines() if line.strip()]
    return [Paragraph(f"• {paragraph_text(item)}", style) for item in items]


def draw_keep(c: canvas.Canvas, flowables: list, x: float, y_top: float, w: float, h: float, mode: str = "shrink") -> None:
    box = KeepInFrame(w, h, flowables, mode=mode, vAlign="TOP", hAlign="LEFT")
    box.wrapOn(c, w, h)
    box.drawOn(c, x, y_top - h)


def fit_paragraph(text: str, style: ParagraphStyle, width: float, max_height: float, min_size: float = 8.0) -> Tuple[Paragraph, float]:
    font_size = float(style.fontSize)
    base_leading = float(style.leading)
    while font_size >= min_size:
        ratio = font_size / float(style.fontSize)
        test_style = ParagraphStyle(
            f"{style.name}_{font_size:.1f}",
            parent=style,
            fontSize=font_size,
            leading=max(font_size + 1.5, base_leading * ratio),
        )
        para = Paragraph(paragraph_text(text), test_style)
        _, needed_h = para.wrap(width, 10000)
        if needed_h <= max_height:
            return para, needed_h
        font_size -= 0.8

    test_style = ParagraphStyle(
        f"{style.name}_min",
        parent=style,
        fontSize=min_size,
        leading=max(min_size + 1.5, min_size * 1.25),
    )
    para = Paragraph(paragraph_text(text), test_style)
    _, needed_h = para.wrap(width, 10000)
    return para, min(max_height, needed_h)


def draw_paragraph_fit(c: canvas.Canvas, text: str, style: ParagraphStyle, x: float, y_top: float, width: float, max_height: float, min_size: float = 8.0) -> float:
    para, needed_h = fit_paragraph(text, style, width, max_height, min_size=min_size)
    if needed_h > max_height:
        draw_keep(c, [para], x, y_top, width, max_height)
        return max_height
    para.drawOn(c, x, y_top - needed_h)
    return needed_h


def draw_wordmark(
    c: canvas.Canvas,
    brand_name: str,
    brand_font_path: str,
    x_center: float,
    y_top: float,
    max_width: float,
    max_height: float,
    scale_factor: float = 1.0,
) -> float:
    text = (brand_name or "Adakan Software").strip()
    if not text:
        return 0.0

    color_rgb = (11, 18, 32, 255)
    if brand_font_path and Path(brand_font_path).exists():
        try:
            from PIL import ImageDraw, ImageFont

            render_size = int(260 * max(0.7, min(1.5, scale_factor)))
            font = ImageFont.truetype(brand_font_path, render_size)
            bbox = font.getbbox(text)
            width = max(1, bbox[2] - bbox[0])
            height = max(1, bbox[3] - bbox[1])
            draw_scale = min(max_width / width, max_height / height)
            target_w = width * draw_scale
            target_h = height * draw_scale
            img = Image.new("RGBA", (width + 80, height + 60), (255, 255, 255, 0))
            draw = ImageDraw.Draw(img)
            draw.text((40 - bbox[0], 30 - bbox[1]), text, font=font, fill=color_rgb)
            x = x_center - target_w / 2
            y = y_top - target_h
            c.drawImage(ImageReader(img), x, y, width=target_w, height=target_h, mask="auto")
            return target_h
        except Exception:
            pass

    font_name = FONT_BOLD
    size = min(26 * scale_factor, max_height)
    while size >= 12:
        width = pdfmetrics.stringWidth(text, font_name, size)
        if width <= max_width and size <= max_height:
            break
        size -= 1
    c.setFont(font_name, size)
    c.setFillColor(colors.HexColor("#0B1220"))
    c.drawCentredString(x_center, y_top - size, text)
    return size + 2


def _trim_logo_bitmap(img: Image.Image) -> Image.Image:
    rgba = img.convert("RGBA")
    alpha = rgba.getchannel("A")
    bbox = alpha.getbbox()

    if bbox:
        left, top, right, bottom = bbox
        pad_x = max(4, int((right - left) * 0.03))
        pad_y = max(4, int((bottom - top) * 0.03))
        bbox = (
            max(0, left - pad_x),
            max(0, top - pad_y),
            min(rgba.width, right + pad_x),
            min(rgba.height, bottom + pad_y),
        )
        rgba = rgba.crop(bbox)
    else:
        rgb = rgba.convert("RGB")
        bg = rgb.getpixel((0, 0))
        mask = Image.new("L", rgb.size, 0)
        src = rgb.load()
        dst = mask.load()
        for y in range(rgb.height):
            for x in range(rgb.width):
                r, g, b = src[x, y]
                if abs(r - bg[0]) + abs(g - bg[1]) + abs(b - bg[2]) > 24:
                    dst[x, y] = 255
        bbox = mask.getbbox()
        if bbox:
            left, top, right, bottom = bbox
            pad_x = max(4, int((right - left) * 0.03))
            pad_y = max(4, int((bottom - top) * 0.03))
            rgba = rgba.crop((
                max(0, left - pad_x),
                max(0, top - pad_y),
                min(rgba.width, right + pad_x),
                min(rgba.height, bottom + pad_y),
            ))

    longest = max(rgba.size)
    if longest < 1800:
        scale_up = 1800 / max(1, longest)
        rgba = rgba.resize((max(1, int(rgba.width * scale_up)), max(1, int(rgba.height * scale_up))), Image.LANCZOS)
    return rgba


def _trim_svg_drawing(drawing):
    try:
        x1, y1, x2, y2 = drawing.getBounds()
        w = max(1.0, x2 - x1)
        h = max(1.0, y2 - y1)
        pad_x = w * 0.03
        pad_y = h * 0.03
        return drawing, x1 - pad_x, y1 - pad_y, w + pad_x * 2, h + pad_y * 2
    except Exception:
        return drawing, 0.0, 0.0, float(getattr(drawing, "width", 1.0) or 1.0), float(getattr(drawing, "height", 1.0) or 1.0)


def draw_logo(
    c: canvas.Canvas,
    logo_path: str,
    x_center: float,
    y_top: float,
    max_w: float,
    max_h: float,
    accent: colors.Color,
    scale_factor: float = 1.0,
) -> float:
    max_w = min((max_w * scale_factor), PAGE_W - 82)
    max_h = min((max_h * scale_factor), 248)

    path = Path(logo_path) if logo_path else None
    if path and path.exists():
        ext = path.suffix.lower()
        try:
            if ext == ".svg" and svg2rlg is not None:
                drawing = svg2rlg(str(path))
                if drawing and drawing.width and drawing.height:
                    drawing, bx, by, bw, bh = _trim_svg_drawing(drawing)
                    scale = min(max_w / max(1.0, bw), max_h / max(1.0, bh))
                    target_w = bw * scale
                    target_h = bh * scale
                    x = x_center - target_w / 2
                    y = y_top - target_h
                    c.saveState()
                    c.translate(x, y)
                    c.scale(scale, scale)
                    c.translate(-bx, -by)
                    renderPDF.draw(drawing, c, 0, 0)
                    c.restoreState()
                    return target_h

            with Image.open(path) as img:
                img_rgba = _trim_logo_bitmap(img)
                width_px, height_px = img_rgba.size

            aspect = width_px / max(1, height_px)
            target_w = min(max_w, max_h * aspect)
            target_h = target_w / max(aspect, 0.01)
            if target_h > max_h:
                target_h = max_h
                target_w = target_h * aspect
            x = x_center - target_w / 2
            y = y_top - target_h
            c.drawImage(ImageReader(img_rgba), x, y, width=target_w, height=target_h, mask="auto")
            return target_h
        except Exception:
            pass

    badge_w, badge_h = 186, 82
    x = x_center - badge_w / 2
    y = y_top - badge_h
    c.setFillColor(mix(accent, colors.white, 0.88))
    c.roundRect(x, y, badge_w, badge_h, 20, fill=1, stroke=0)
    c.setFillColor(accent)
    c.setFont(FONT_BOLD, 19)
    c.drawCentredString(x_center, y + 31, "AS")
    return badge_h


def draw_card(c: canvas.Canvas, x: float, y_top: float, w: float, h: float, label: str, value: str, st: dict[str, ParagraphStyle]) -> None:
    c.setFillColor(colors.white)
    c.setStrokeColor(colors.HexColor("#D8E2EF"))
    c.roundRect(x, y_top - h, w, h, 16, fill=1, stroke=1)

    inner_x = x + 10
    inner_w = w - 20

    c.setStrokeColor(colors.HexColor("#E7EEF7"))
    c.setLineWidth(1)
    c.line(x + 12, y_top - 26, x + w - 12, y_top - 26)

    draw_keep(
        c,
        [Paragraph(paragraph_text(label.upper()), st["label_card"])],
        inner_x,
        y_top - 9,
        inner_w,
        12,
    )
    draw_keep(
        c,
        [Paragraph(paragraph_text(value or "-"), st["value_card"])],
        inner_x,
        y_top - 33,
        inner_w,
        h - 38,
    )


def draw_box(
    c: canvas.Canvas,
    x: float,
    y_top: float,
    w: float,
    h: float,
    title: str,
    body_flowables: list,
    accent: colors.Color,
    st: dict[str, ParagraphStyle],
    fill: colors.Color = colors.white,
) -> None:
    c.setFillColor(fill)
    c.setStrokeColor(colors.HexColor("#D8E2EF"))
    c.roundRect(x, y_top - h, w, h, 18, fill=1, stroke=1)
    c.setFillColor(mix(accent, colors.white, 0.90))
    tag_w = max(112, min(194, 20 + pdfmetrics.stringWidth(title, FONT_BOLD, 8) + 28))
    c.roundRect(x + 16, y_top - 22, tag_w, 20, 10, fill=1, stroke=0)
    draw_keep(c, [Paragraph(paragraph_text(title), st["accent_tag"])], x + 16, y_top - 6, tag_w, 12)
    draw_keep(c, body_flowables, x + 16, y_top - 34, w - 32, h - 46)


def draw_paragraph_block(c: canvas.Canvas, flowables: list[Paragraph], x: float, y_top: float, width: float, bottom_y: float) -> None:
    current_y = y_top
    for flowable in flowables:
        _, h = flowable.wrap(width, max(10, current_y - bottom_y))
        if current_y - h < bottom_y:
            break
        flowable.drawOn(c, x, current_y - h)
        current_y -= h + 6


def draw_footer(c: canvas.Canvas, data: ProposalData, page_no: int, total_pages: int) -> None:
    c.setStrokeColor(colors.HexColor("#D8E2EF"))
    c.line(MARGIN, 46, PAGE_W - MARGIN, 46)
    c.setFillColor(colors.HexColor("#64748B"))
    c.setFont(FONT_REGULAR, 8.5)
    c.drawString(MARGIN, 34, f"{data.brand_name} - {data.doc_type}")
    c.drawCentredString(PAGE_W / 2, 34, CONTACT_LINE)
    c.drawRightString(PAGE_W - MARGIN, 34, f"Sayfa {page_no} / {total_pages}")


def parse_price_lines(raw: str) -> list[Tuple[str, str]]:
    rows: list[Tuple[str, str]] = []
    for line in (raw or "").splitlines():
        line = line.strip()
        if not line:
            continue
        if "|" in line:
            desc, amount = line.split("|", 1)
            rows.append((desc.strip(), amount.strip()))
        else:
            rows.append((line, ""))
    return rows


def _fit_string(text: str, font: str, max_size: float, min_size: float, max_width: float) -> Tuple[str, float]:
    size = max_size
    while size > min_size and pdfmetrics.stringWidth(text, font, size) > max_width:
        size -= 0.5
    return text, size


def draw_price_table(c: canvas.Canvas, x: float, y_top: float, w: float, rows: list[Tuple[str, str]], total: str, accent: colors.Color) -> float:
    header_h = 20
    row_h = 19
    total_h = 26
    table_h = header_h + row_h * len(rows) + total_h

    c.setFillColor(colors.white)
    c.setStrokeColor(colors.HexColor("#D8E2EF"))
    c.roundRect(x, y_top - table_h, w, table_h, 12, fill=1, stroke=1)

    # Başlık satırı
    c.setFillColor(mix(accent, colors.white, 0.90))
    c.roundRect(x + 1, y_top - header_h - 1, w - 2, header_h, 10, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#0F172A"))
    c.setFont(FONT_BOLD, 8.5)
    c.drawString(x + 14, y_top - header_h + 6, "KALEM")
    c.drawRightString(x + w - 14, y_top - header_h + 6, "TUTAR")

    current_y = y_top - header_h
    amount_w = w * 0.32
    desc_w = w - amount_w - 42

    for desc, amount in rows:
        c.setStrokeColor(colors.HexColor("#E7EEF7"))
        c.line(x + 10, current_y - row_h, x + w - 10, current_y - row_h)
        _, size = _fit_string(desc or "-", FONT_REGULAR, 9.2, 7.0, desc_w)
        c.setFillColor(colors.HexColor("#1E293B"))
        c.setFont(FONT_REGULAR, size)
        c.drawString(x + 14, current_y - row_h + 6, desc or "-")
        _, size = _fit_string(amount or "-", FONT_BOLD, 9.2, 7.0, amount_w - 14)
        c.setFillColor(colors.HexColor("#0F172A"))
        c.setFont(FONT_BOLD, size)
        c.drawRightString(x + w - 14, current_y - row_h + 6, amount or "-")
        current_y -= row_h

    # Net tutar satırı
    c.setStrokeColor(accent)
    c.setLineWidth(1.2)
    c.line(x + 10, current_y - total_h + 8, x + w - 10, current_y - total_h + 8)
    c.setFillColor(accent)
    c.setFont(FONT_BOLD, 10)
    c.drawString(x + 14, current_y - total_h + 12, "Net Tutar")
    _, size = _fit_string(total or "-", FONT_BOLD, 12, 8.5, amount_w - 14)
    c.setFont(FONT_BOLD, size)
    c.drawRightString(x + w - 14, current_y - total_h + 12, total or "-")
    return table_h


def sanitize_filename(text: str) -> str:
    cleaned = re.sub(r"[^0-9A-Za-zçğıöşÜÇĞİÖŞ_\-]+", "_", (text or "").strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    return cleaned or "teklif"


def suggest_pdf_filename(data: ProposalData) -> str:
    package = (data.package_name or "").lower()
    if "logo" in package:
        kind = "logo_tasarimi_teklifi"
    elif "web" in package or "site" in package:
        kind = "web_teklifi"
    elif "crm" in package or "erp" in package or "tableflow" in package or "yazilim" in package:
        kind = "yazilim_teklifi"
    else:
        kind = "teklif"
    return f"{sanitize_filename(data.client_name or 'musteri')}_{kind}.pdf"


# ---------- Teklif geçmişi ----------

def save_quote_history(data: ProposalData) -> Path:
    HISTORY_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = HISTORY_DIR / f"{stamp}_{sanitize_filename(data.client_name or 'musteri')}.json"
    payload = data.to_json_dict()
    payload["saved_at"] = datetime.now().strftime("%d.%m.%Y %H:%M")
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def list_quote_history() -> list[Path]:
    if not HISTORY_DIR.exists():
        return []
    return sorted(HISTORY_DIR.glob("*.json"), reverse=True)


def load_quote_json(path: Path) -> ProposalData:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return ProposalData.from_json_dict(payload)


def build_pdf(data: ProposalData, output_path: str) -> None:
    accent = hex_color(data.accent_hex)
    bg_top = mix(accent, colors.white, 0.93)
    panel_fill = mix(accent, colors.white, 0.88)
    st = styles(accent, BRAND_FONT_NAME)
    logo_scale = parse_percent(data.logo_scale, default=100)
    wordmark_scale = parse_percent(data.wordmark_scale, default=100)

    c = canvas.Canvas(output_path, pagesize=A4)
    c.setTitle(f"{data.client_name or 'Teklif'} - {data.brand_name or 'Adakan Software'}")
    c.setAuthor(data.brand_name or "Adakan Software")
    c.setSubject(data.doc_type or "Kurumsal Teklif")

    # ---------- Önden hesap: fiyat tablosu + kapsam sayfalama ----------
    price_rows = parse_price_lines(data.price_lines)
    scope_paras = bullet_paragraphs(data.scope, st["bullet"]) or [Paragraph("• Teslim içeriği girilmedi.", st["bullet"])]

    left_w_pre = PAGE_W * 0.58 - MARGIN
    inner_w_left = left_w_pre - 36
    inner_w_full = PAGE_W - 2 * MARGIN - 36
    price_table_h = (
        20 + 19 * len(price_rows) + 26 if price_rows else 0
    )
    scope_box_h = 548 - (price_table_h + 14 if price_rows else 0)
    cap_first = scope_box_h - 74
    over_box_h = PAGE_H - 140
    cap_over = over_box_h - 74

    scope_chunks: list[list[Paragraph]] = []
    cur_chunk: list[Paragraph] = []
    cur_h = 0.0
    cur_w = inner_w_left
    cur_cap = cap_first
    for para in scope_paras:
        _, h = para.wrap(cur_w, 10000)
        need = h + (6 if cur_chunk else 0)
        if cur_chunk and cur_h + need > cur_cap:
            scope_chunks.append(cur_chunk)
            cur_chunk = []
            cur_h = 0.0
            cur_w = inner_w_full
            cur_cap = cap_over
            need = h
        cur_chunk.append(para)
        cur_h += need
    if cur_chunk:
        scope_chunks.append(cur_chunk)

    total_pages = 1 + len(scope_chunks)

    # ---------- Page 1 ----------
    c.setFillColor(colors.white)
    c.rect(0, 0, PAGE_W, PAGE_H, stroke=0, fill=1)

    header_top = PAGE_H - 28
    header_h = 320
    header_bottom = header_top - header_h
    c.setFillColor(bg_top)
    c.roundRect(24, header_bottom, PAGE_W - 48, header_h, 30, fill=1, stroke=0)

    current_y = header_top - 14
    logo_base_w = 300 if data.show_wordmark else 392
    logo_base_h = 174 if data.show_wordmark else 222
    logo_priority = 1.24 if data.show_wordmark else 1.28
    logo_height = draw_logo(c, data.logo_path, PAGE_W / 2, current_y, logo_base_w, logo_base_h, accent, scale_factor=logo_scale * logo_priority)
    current_y -= logo_height + 12

    if data.show_wordmark:
        wordmark_height = draw_wordmark(
            c,
            data.brand_name,
            data.brand_font_path,
            PAGE_W / 2,
            current_y,
            PAGE_W - 210,
            28,
            scale_factor=wordmark_scale,
        )
        current_y -= wordmark_height + 12

    if data.show_doc_type_tag and (data.doc_type or "").strip():
        tag_text = (data.doc_type or "").strip()
        tag_w = max(168, min(258, pdfmetrics.stringWidth(tag_text, FONT_BOLD, 8.5) + 34))
        tag_h = 22
        c.setFillColor(mix(accent, colors.white, 0.91))
        c.roundRect(PAGE_W / 2 - tag_w / 2, current_y - tag_h, tag_w, tag_h, 11, fill=1, stroke=0)
        draw_keep(c, [Paragraph(paragraph_text(tag_text), st["hero_tag"])], PAGE_W / 2 - tag_w / 2, current_y - 6, tag_w, 10)
        current_y -= tag_h + 12

    current_y -= draw_paragraph_fit(c, data.headline or "Teklif Başlığı", st["title"], MARGIN + 20, current_y, PAGE_W - (MARGIN + 20) * 2, 60, min_size=16)
    current_y -= 6
    current_y -= draw_paragraph_fit(c, data.summary or "", st["sub"], MARGIN + 36, current_y, PAGE_W - (MARGIN + 36) * 2, 42, min_size=8)

    y_cards = min(header_bottom - 16, current_y - 14)
    gap = 10
    card_w = (PAGE_W - 2 * MARGIN - 3 * gap) / 4
    labels_values = [
        ("Müşteri", data.client_name),
        ("Paket", data.package_name),
        ("Teslim", data.timeline),
        ("Geçerlilik", data.validity),
    ]
    for idx, (label, value) in enumerate(labels_values):
        draw_card(c, MARGIN + idx * (card_w + gap), y_cards, card_w, 64, label, value, st)

    price_y = y_cards - 80
    price_h = 78
    c.setFillColor(colors.HexColor("#091630"))
    c.roundRect(MARGIN, price_y - price_h, PAGE_W - 2 * MARGIN, price_h, 22, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#B7C6E2"))
    c.setFont(FONT_REGULAR, 9)
    c.drawString(MARGIN + 18, price_y - 18, "Teklif Tutarı")
    c.drawString(PAGE_W - MARGIN - 110, price_y - 18, "Tarih")
    c.setFillColor(colors.white)
    c.setFont(FONT_BOLD, 23)
    c.drawString(MARGIN + 18, price_y - 52, data.price or "-")
    c.setFont(FONT_BOLD, 12)
    c.drawRightString(PAGE_W - MARGIN - 18, price_y - 50, data.proposal_date or "-")

    left_x = MARGIN
    right_x = PAGE_W / 2 + 6
    col_w = PAGE_W / 2 - MARGIN - 12
    box_y_top = price_y - 86

    draw_box(
        c,
        left_x,
        box_y_top,
        col_w,
        172,
        data.page1_left_title or "Sistem Yaklaşımı",
        [
            Paragraph(paragraph_text(data.doc_type or "Kurumsal Web Sistemleri Teklifi"), st["section"]),
            Paragraph("<br/>" + paragraph_text(data.why_us or ""), st["body"]),
        ],
        accent,
        st,
    )
    draw_box(
        c,
        right_x,
        box_y_top,
        col_w,
        172,
        data.page1_right_title or "İşleyiş ve Teslim",
        [Paragraph(paragraph_text(data.process or ""), st["body"])],
        accent,
        st,
    )

    draw_footer(c, data, 1, total_pages)
    c.showPage()

    # ---------- Page 2 ----------
    c.setFillColor(colors.white)
    c.rect(0, 0, PAGE_W, PAGE_H, stroke=0, fill=1)
    c.setFillColor(mix(accent, colors.white, 0.94))
    c.roundRect(24, PAGE_H - 144, PAGE_W - 48, 108, 30, fill=1, stroke=0)
    draw_keep(c, [Paragraph(paragraph_text(data.page2_left_title or "Modüller ve Teslim Kapsamı"), st["title"])], MARGIN, PAGE_H - 56, PAGE_W - 2 * MARGIN, 28)
    draw_keep(c, [Paragraph(paragraph_text(f"{data.client_name or 'Müşteri'} için hazırlanan sistem kapsamı"), st["mini"])], MARGIN, PAGE_H - 84, PAGE_W - 2 * MARGIN, 16)

    left_w = PAGE_W * 0.58 - MARGIN
    right_w = PAGE_W - 2 * MARGIN - left_w - 12
    left_x = MARGIN
    right_x = left_x + left_w + 12
    top_y = PAGE_H - 168

    # Sol kapsam kutusu (fiyat tablosu varsa yükseklik azalır)
    c.setFillColor(colors.white)
    c.setStrokeColor(colors.HexColor("#D8E2EF"))
    c.roundRect(left_x, top_y - scope_box_h, left_w, scope_box_h, 18, fill=1, stroke=1)
    c.setFillColor(mix(accent, colors.white, 0.90))
    left_tag = data.page2_left_title or "Teslim Modülleri"
    tag_w = max(122, min(206, 20 + pdfmetrics.stringWidth(left_tag, FONT_BOLD, 8) + 28))
    c.roundRect(left_x + 16, top_y - 22, tag_w, 20, 10, fill=1, stroke=0)
    draw_keep(c, [Paragraph(paragraph_text(left_tag), st["accent_tag"])], left_x + 16, top_y - 6, tag_w, 12)
    draw_paragraph_block(c, scope_chunks[0], left_x + 18, top_y - 50, left_w - 36, top_y - scope_box_h + 24)

    # Kalem kalem fiyat tablosu
    if price_rows:
        draw_price_table(c, left_x, top_y - scope_box_h - 14, left_w, price_rows, data.price or "-", accent)

    why_lines = [line.strip() for line in (data.why_us or "").splitlines() if line.strip()]
    why_short = " ".join(why_lines[:3]) if why_lines else (data.why_us or "")
    process_lines = [line.strip() for line in (data.process or "").splitlines() if line.strip()]
    process_short = " ".join(process_lines[:3]) if process_lines else (data.process or "")

    draw_box(
        c,
        right_x,
        top_y,
        right_w,
        168,
        data.page2_why_title or "Neden Web Sistemi?",
        [Paragraph(paragraph_text(why_short), st["body_tight"])],
        accent,
        st,
    )
    draw_box(
        c,
        right_x,
        top_y - 184,
        right_w,
        154,
        data.page2_process_title or "Süreç Özeti",
        [Paragraph(paragraph_text(process_short), st["body_tight"])],
        accent,
        st,
    )
    draw_box(
        c,
        right_x,
        top_y - 354,
        right_w,
        104,
        data.page2_next_title or "Sonraki Adım",
        [Paragraph(paragraph_text(data.cta or ""), st["body_tight"])],
        accent,
        st,
        fill=mix(accent, colors.white, 0.965),
    )

    c.setFillColor(panel_fill)
    c.roundRect(right_x, top_y - 476 - 114, right_w, 114, 18, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#0F172A"))
    c.setFont(FONT_REGULAR, 9)
    c.drawString(right_x + 18, top_y - 494, "Net Tutar")
    c.setFont(FONT_BOLD, 20)
    c.drawString(right_x + 18, top_y - 528, data.price or "-")
    c.setFont(FONT_REGULAR, 9)
    c.drawString(right_x + 18, top_y - 550, f"Teslim: {data.timeline or '-'}")
    c.drawString(right_x + 18, top_y - 566, f"Geçerlilik: {data.validity or '-'}")

    draw_footer(c, data, 2, total_pages)
    c.showPage()

    # ---------- Taşan kapsam sayfaları ----------
    for page_idx, chunk in enumerate(scope_chunks[1:], start=3):
        c.setFillColor(colors.white)
        c.rect(0, 0, PAGE_W, PAGE_H, stroke=0, fill=1)
        c.setFillColor(mix(accent, colors.white, 0.94))
        c.roundRect(24, PAGE_H - 104, PAGE_W - 48, 68, 24, fill=1, stroke=0)
        draw_keep(c, [Paragraph(paragraph_text(f"{left_tag} (devam)"), st["title"])], MARGIN, PAGE_H - 44, PAGE_W - 2 * MARGIN, 28)

        c.setFillColor(colors.white)
        c.setStrokeColor(colors.HexColor("#D8E2EF"))
        c.roundRect(MARGIN, 60, PAGE_W - 2 * MARGIN, over_box_h, 18, fill=1, stroke=1)
        draw_paragraph_block(c, chunk, MARGIN + 18, PAGE_H - 130, inner_w_full, 84)

        draw_footer(c, data, page_idx, total_pages)
        c.showPage()

    c.save()


DEFAULTS = {
    "brand_name": "Adakan Software",
    "client_name": "Örnek Müşteri Ltd.",
    "proposal_date": "09.03.2026",
    "doc_type": "Kurumsal Web Sistemleri Teklifi",
    "package_name": "Premium Web Sistem Paketi",
    "timeline": "10 - 18 Gün",
    "price": "18.000 TL",
    "validity": "15 Gün",
    "headline": "İş Süreçlerinizi Dijitalleştirecek Premium Web Sistem Çözümü",
    "summary": "Bu teklif, firmanız için yalnızca vitrin görevi gören bir web sitesi değil; talep, kayıt, randevu, form ve operasyon akışlarını dijitalleştiren profesyonel bir web sistemi oluşturmak amacıyla hazırlanmıştır.",
    "scope": "Yönetim panelli özel web sistemi altyapısı\nMobil uyumlu kullanıcı arayüzü\nRol bazlı giriş ve yetkilendirme\nForm, talep veya randevu akışı\nYönetim paneli üzerinden kayıt yönetimi\nWhatsApp / e-posta yönlendirme entegrasyonu\nTemel raporlama ve durum takibi\nYayın öncesi test, revize ve canlıya alma desteği",
    "why_us": "Hazır tema görünümü yerine doğrudan iş akışınıza uygun çalışan bir sistem kurgulanır. Amaç yalnızca iyi görünen bir arayüz değil; operasyonu hızlandıran, veri toplayan ve yönetilebilir bir dijital yapı oluşturmaktır.",
    "process": "İlk aşamada ihtiyaç analizi yapılır ve sistem modülleri netleştirilir. Ardından kullanıcı ekranları, veri akışı ve yönetim paneli planlanır. Geliştirme, test ve revize sürecinden sonra proje canlıya alınır.",
    "cta": "Onay sonrasında modül listesi, teslim planı ve gerekli içerikler netleştirilir. Ardından geliştirme süreci başlatılır ve proje kontrollü şekilde yayına alınır.",
    "accent_hex": "2563EB",
    "logo_scale": "105",
    "wordmark_scale": "84",
    "page1_left_title": "Sistem Yaklaşımı",
    "page1_right_title": "İşleyiş ve Teslim",
    "page2_left_title": "Teslim Modülleri",
    "page2_why_title": "Neden Web Sistemi?",
    "page2_process_title": "Süreç Özeti",
    "page2_next_title": "Sonraki Adım",
    "logo_path": "",
    "brand_font_path": DEFAULT_BRAND_FONT_PATH,
    "show_wordmark": True,
    "show_doc_type_tag": True,
    "price_lines": "",
}


# adakansoftware.com fiyat sayfalarından alınan paket şablonları
TEMPLATES: dict[str, dict[str, str]] = {
    "Özel (elle doldur)": {},
    "Web Sitesi - Başlangıç": {
        "doc_type": "Web Tasarım Teklifi",
        "package_name": "Başlangıç Web Paketi",
        "price": "15.000 TL'den başlayan",
        "timeline": "7 - 10 Gün",
        "validity": "15 Gün",
        "headline": "Kurumsal Varlığınızı Dijitalleştiren Başlangıç Web Sitesi",
        "summary": "Firmanız için temel dijital vitrin görevi görecek, SEO uyumlu ve mobil uyumlu kurumsal web sitesi teklifidir.",
        "scope": "4 - 5 sayfa responsive tasarım\nİletişim formu\nTemel SEO: sayfa başlığı, meta açıklama, sitemap ve robots.txt\n2 revizyon turu\nİlk ay kapsamdaki hata düzeltme",
        "why_us": "Her projede hazır şablon yerine firmaya özel tasarım uygulanır. SEO temelleri baştan doğru kurgulanır; site yalnızca görünmez, bulunur olur.",
        "process": "İhtiyaç ve içerik analizi yapılır, sayfa yapısı netleştirilir. Tasarım onayı sonrası geliştirme ve test süreci tamamlanır, site yayına alınır. Ödeme: %40 başlangıçta, %30 tasarım onayında, %30 yayında.",
        "cta": "Onay sonrasında içerik ve görseller netleştirilir, proje takvimi başlar. Domain ve hosting size aittir; talebe göre yönlendirme sağlanır.",
        "page2_why_title": "Neden Web Sitesi?",
    },
    "Web Sitesi - Profesyonel": {
        "doc_type": "Web Tasarım Teklifi",
        "package_name": "Profesyonel Web Paketi",
        "price": "25.000 TL'den başlayan",
        "timeline": "10 - 18 Gün",
        "validity": "15 Gün",
        "headline": "Yönetim Panelli, SEO Odaklı Profesyonel Web Siteniz",
        "summary": "İçerikleri kendiniz yönetebileceğiniz, teklif formlarıyla müşteri toplayan ve arama motorlarında güçlü konumlanan profesyonel web sitesi teklifidir.",
        "scope": "Responsive içerik sayfaları\nİletişim ve teklif formu\nYönetim paneli\nBaşlangıç SEO kapsamının tamamı\nSayfa bazlı anahtar kelime eşlemesi ve başlık hiyerarşisi\nİç bağlantılar ve uygun yapılandırılmış veri\n2 revizyon turu\nİlk ay kapsamdaki hata düzeltme",
        "why_us": "Hazır tema görünümü yerine doğrudan iş akışınıza uygun çalışan bir yapı kurgulanır. Amaç yalnızca iyi görünen bir arayüz değil; operasyonu hızlandıran, veri toplayan ve yönetilebilir bir dijital yapı oluşturmaktır.",
        "process": "İlk aşamada ihtiyaç analizi yapılır ve sayfa yapısı netleştirilir. Ardından tasarım, geliştirme ve test süreci tamamlanır. Ödeme: %40 başlangıçta, %30 tasarım onayında, %30 yayında.",
        "cta": "Onay sonrasında içerik ve görseller netleştirilir, geliştirme süreci başlar ve proje kontrollü şekilde yayına alınır.",
        "page2_why_title": "Neden Web Sistemi?",
    },
    "Web Sitesi - Premium": {
        "doc_type": "Kurumsal Web Sistemleri Teklifi",
        "package_name": "Premium Web Paketi",
        "price": "40.000 TL'den başlayan",
        "timeline": "15 - 25 Gün",
        "validity": "15 Gün",
        "headline": "Çift Dilli, Gelişmiş Akışlı Premium Web Sistemi",
        "summary": "TR/EN çift dil desteği, gelişmiş form akışları ve yönetim paneline bağlı operasyon özellikleriyle premium web sistemi teklifidir.",
        "scope": "Profesyonel paketin tüm kapsamı\nTR/EN çift dil\n1 gelişmiş form akışı (örn. randevu talebi)\nAkışın yönetim paneline bağlanması\nProfesyonel SEO kapsamı + TR/EN dil eşlemesi (hreflang)\nYönlendirme, canonical ve taranabilirlik denetimi\n2 revizyon turu\nİlk ay kapsamdaki hata düzeltme",
        "why_us": "Hazır tema görünümü yerine doğrudan iş akışınıza uygun çalışan bir sistem kurgulanır. Amaç yalnızca iyi görünen bir arayüz değil; operasyonu hızlandıran, veri toplayan ve yönetilebilir bir dijital yapı oluşturmaktır.",
        "process": "İlk aşamada ihtiyaç analizi yapılır ve sistem modülleri netleştirilir. Ardından kullanıcı ekranları, veri akışı ve yönetim paneli planlanır. Geliştirme, test ve revize sürecinden sonra proje canlıya alınır. Ödeme: %40 başlangıçta, %30 tasarım onayında, %30 yayında.",
        "cta": "Onay sonrasında modül listesi, teslim planı ve gerekli içerikler netleştirilir. Ardından geliştirme süreci başlatılır ve proje kontrollü şekilde yayına alınır.",
        "page2_why_title": "Neden Web Sistemi?",
    },
    "Logo Tasarımı - Temel": {
        "doc_type": "Logo Tasarım Teklifi",
        "package_name": "Temel Logo Paketi",
        "price": "2.500 TL'den başlayan",
        "timeline": "3 - 5 Gün",
        "validity": "15 Gün",
        "headline": "Markanızın İlk İzlenimi: Temel Logo Tasarımı",
        "summary": "Markanız için tek konsept üzerine çalışan, hızlı ve net bir logo tasarım süreci teklifidir.",
        "scope": "1 konsept\n2 revizyon turu\nAçık/koyu versiyon\nSVG + PNG teslimi",
        "why_us": "Logo, markanın ilk saniyede kazandırdığı izlenimdir. Konseptler firmanızın sektörüne, hedef kitlesine ve tonuna göre sıfırdan üretilir; stok görsel veya yapay şablon kullanılmaz.",
        "process": "Brief alınır, sektör ve rakip analizi yapılır. Konsept sunulur, revizyon turları uygulanır ve seçilen logo açık/koyu versiyonlarıyla teslim edilir. Ek revizyon turları ayrıca fiyatlandırılır.",
        "cta": "Onay sonrasında brief formu gönderilir ve tasarım süreci başlar. Kapsam yalnızca logo tasarımıdır; kartuş, antetli kağıt ve kurumsal kimlik çalışması dahil değildir.",
        "page2_why_title": "Neden Profesyonel Logo?",
    },
    "Logo Tasarımı - Standart": {
        "doc_type": "Logo Tasarım Teklifi",
        "package_name": "Standart Logo Paketi",
        "price": "4.000 TL'den başlayan",
        "timeline": "4 - 7 Gün",
        "validity": "15 Gün",
        "headline": "Çok Konseptli Standart Logo Tasarımı",
        "summary": "İki ayrı konsept arasından seçim yapabileceğiniz, yatay varyasyon da içeren logo tasarım teklifidir.",
        "scope": "2 konsept\n2 revizyon turu\nAçık/koyu versiyon ve yatay varyasyon\nSVG + PNG teslimi",
        "why_us": "Logo, markanın ilk saniyede kazandırdığı izlenimdir. Konseptler firmanızın sektörüne, hedef kitlesine ve tonuna göre sıfırdan üretilir; stok görsel veya yapay şablon kullanılmaz.",
        "process": "Brief alınır, sektör ve rakip analizi yapılır. İki konsept sunulur, seçim sonrası revizyon turları uygulanır ve logo tüm varyasyonlarıyla teslim edilir. Ek revizyon turları ayrıca fiyatlandırılır.",
        "cta": "Onay sonrasında brief formu gönderilir ve tasarım süreci başlar. Kapsam yalnızca logo tasarımıdır; kartuş, antetli kağıt ve kurumsal kimlik çalışması dahil değildir.",
        "page2_why_title": "Neden Profesyonel Logo?",
    },
    "Logo Tasarımı - Premium": {
        "doc_type": "Logo Tasarım Teklifi",
        "package_name": "Premium Logo Paketi",
        "price": "5.000 TL'den başlayan",
        "timeline": "5 - 10 Gün",
        "validity": "15 Gün",
        "headline": "Tam Varyasyon Setli Premium Logo Tasarımı",
        "summary": "Üç konsept, geniş revizyon hakkı ve tüm kullanım varyasyonlarıyla kapsamlı logo tasarım teklifidir.",
        "scope": "3 konsept\n3 revizyon turu\nYatay/dikey/ikon varyasyonları\nSVG + PNG ve kaynak dosya teslimi",
        "why_us": "Logo, markanın ilk saniyede kazandırdığı izlenimdir. Konseptler firmanızın sektörüne, hedef kitlesine ve tonuna göre sıfırdan üretilir; kaynak dosya teslimi ile ileride her platformda kullanım güvence altına alınır.",
        "process": "Brief alınır, sektör ve rakip analizi yapılır. Üç konsept sunulur, seçim sonrası revizyon turları uygulanır ve logo tüm varyasyonları ve kaynak dosyasıyla teslim edilir. Ek revizyon turları ayrıca fiyatlandırılır.",
        "cta": "Onay sonrasında brief formu gönderilir ve tasarım süreci başlar. Kapsam yalnızca logo tasarımıdır; kartuş, antetli kağıt ve kurumsal kimlik çalışması dahil değildir.",
        "page2_why_title": "Neden Profesyonel Logo?",
    },
    "Yazılım Ürünü - CRM": {
        "doc_type": "Yazılım Ürünü Teklifi",
        "package_name": "CRM Sistemi",
        "price": "Kapsama göre teklif",
        "timeline": "Kurulum sonrası aktif",
        "validity": "15 Gün",
        "headline": "Müşteri İlişkilerinizi Tek Panelden Yönetin: CRM",
        "summary": "Müşteri kayıtları, takip ve satış süreçlerinizi tek panelden yöneteceğiniz CRM sistemi için kurulum + aylık bakım modeli teklifidir.",
        "scope": "CRM kurulumu\nVeri geçişi (data migration)\nKullanıcı ve rol tanımları\nKullanıcı eğitimi\nAylık hosting ve yedekleme\nHata düzeltme (bakım kapsamında)",
        "why_us": "Yeni özellik ve entegrasyon talepleri bakım kapsamına dahil değildir; ayrı kapsam ve fiyatlandırma ile ele alınır. Böylece her iki taraf da neyi kapsadığını baştan net bilir.",
        "process": "Kapsam netleştirme toplantısı yapılır. Kurulum bedeli (veri geçişi, kullanıcı/rol yapılandırması, eğitim) ve aylık bakım bedeli ayrı ayrı teklif edilir. Onay sonrası kurulum planlanır.",
        "cta": "Onay sonrasında kapsam toplantısı planlanır, kurulum ve bakım bedelleri netleştirilir.",
        "page2_why_title": "Neden CRM?",
    },
    "Yazılım Ürünü - ERP Lite": {
        "doc_type": "Yazılım Ürünü Teklifi",
        "package_name": "ERP Lite (Yakında)",
        "price": "Kapsama göre teklif",
        "timeline": "Çıkış takvimine bağlı",
        "validity": "15 Gün",
        "headline": "Operasyonunuzu Kolaylaştıracak ERP Lite",
        "summary": "Yakında çıkacak ERP Lite sistemi için kurulum + aylık bakım modeli çerçevesinde ön değerlendirme teklifidir.",
        "scope": "ERP Lite kurulumu (yakında)\nVeri geçişi ve kullanıcı/rol tanımları\nEğitim\nAylık hosting, yedekleme ve hata düzeltme",
        "why_us": "Ürün şu anda geliştirme aşamasındadır; erken katılan müşteriler için kapsam ve fiyat netleştirmesi öncelikli yapılır.",
        "process": "Kurulum kapsamı ve aylık bakım kapsamı için ön toplantı gerekir. Talebiniz kayda alınır, ürün yayın takvimine göre bilgilendirme yapılır.",
        "cta": "İlginizi bildirin; ürün yayınlandığında kapsam ve fiyat teklifiyle ilk sıradan dönüş yapalım.",
        "page2_why_title": "Neden ERP Lite?",
    },
    "Yazılım Ürünü - TableFlow": {
        "doc_type": "Yazılım Ürünü Teklifi",
        "package_name": "TableFlow (Pilot)",
        "price": "Kapsama göre teklif",
        "timeline": "Kurulum sonrası aktif",
        "validity": "15 Gün",
        "headline": "Adisyon ve Sipariş Akışınız Dijitalleşsin: TableFlow",
        "summary": "Adisyon ve sipariş arayüzü TableFlow (pilot aşama) için kurulum + aylık bakım modeli teklifidir.",
        "scope": "TableFlow adisyon ve sipariş arayüzü\nVeri geçişi ve kullanıcı/rol tanımları\nEğitim\nAylık hosting ve yedekleme\nHata düzeltme (bakım kapsamında)",
        "why_us": "Yeni özellik ve entegrasyon talepleri bakım kapsamına dahil değildir; ayrı kapsam ve fiyatlandırma ile ele alınır. Pilot aşamada katılan işletmeler geliştirme önceliklerine doğrudan etki eder.",
        "process": "Kurulum kapsamı ve aylık bakım kapsamı için ön toplantı yapılır. Onay sonrası kurulum, kullanıcı tanımları ve eğitim planlanır.",
        "cta": "Onay sonrasında kapsam toplantısı planlanır, kurulum ve bakım bedelleri netleştirilir.",
        "page2_why_title": "Neden TableFlow?",
    },
}


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Adakan Software - PDF Teklif Oluşturucu")
        self.geometry("1320x900")
        self.minsize(1180, 780)
        self.configure(bg="#0B1020")
        self.logo_path = ""
        self.brand_font_path = DEFAULT_BRAND_FONT_PATH
        self.logo_preview: Optional[ImageTk.PhotoImage] = None
        self.vars: dict[str, tk.StringVar] = {}
        self.bool_vars: dict[str, tk.BooleanVar] = {}
        self.text_widgets: dict[str, tk.Text] = {}
        self._build_ui()
        self._fill_defaults()
        if self.brand_font_path:
            self.font_label.configure(text=Path(self.brand_font_path).name)

    def _build_ui(self) -> None:
        style = ttk.Style(self)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background="#0B1020")
        style.configure("Card.TFrame", background="#11182B")
        style.configure("TLabel", background="#11182B", foreground="#E6EEFF", font=("Segoe UI", 10))
        style.configure("Header.TLabel", background="#11182B", foreground="#FFFFFF", font=("Segoe UI Semibold", 16))
        style.configure("Sub.TLabel", background="#11182B", foreground="#93A4C7", font=("Segoe UI", 9))
        style.configure("TCheckbutton", background="#11182B", foreground="#E6EEFF", font=("Segoe UI", 10))
        style.map("TCheckbutton", background=[("active", "#11182B")])
        style.configure("TButton", font=("Segoe UI Semibold", 10), padding=8)
        style.configure("Accent.TButton", font=("Segoe UI Semibold", 10), padding=10)

        outer = ttk.Frame(self, style="TFrame", padding=16)
        outer.pack(fill="both", expand=True)

        top = ttk.Frame(outer, style="TFrame")
        top.pack(fill="x", pady=(0, 12))
        ttk.Label(top, text="Adakan Software • PDF Teklif Oluşturucu", style="Header.TLabel", background="#0B1020").pack(anchor="w")
        ttk.Label(
            top,
            text="Şablonlardan hızlı teklif üretin; JSON olarak kaydedin, geçmişten geri yükleyin, kalem kalem fiyat tablosuyla PDF oluşturun.",
            style="Sub.TLabel",
            background="#0B1020",
        ).pack(anchor="w", pady=(4, 0))

        main = ttk.Frame(outer, style="TFrame")
        main.pack(fill="both", expand=True)
        main.columnconfigure(0, weight=1)
        main.columnconfigure(1, weight=1)
        main.rowconfigure(0, weight=1)

        left_card = ttk.Frame(main, style="Card.TFrame", padding=16)
        left_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        right_card = ttk.Frame(main, style="Card.TFrame", padding=16)
        right_card.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        left_card.rowconfigure(1, weight=1)
        right_card.rowconfigure(1, weight=1)
        left_card.columnconfigure(0, weight=1)
        right_card.columnconfigure(0, weight=1)

        ttk.Label(left_card, text="Teklif Bilgileri", style="Header.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(left_card, text="İçeriği, başlıkları ve üst alan düzenini buradan özelleştirin.", style="Sub.TLabel").grid(row=0, column=0, sticky="e")

        canvas_form = tk.Canvas(left_card, bg="#11182B", highlightthickness=0)
        canvas_form.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        scrollbar = ttk.Scrollbar(left_card, orient="vertical", command=canvas_form.yview)
        scrollbar.grid(row=1, column=1, sticky="ns", pady=(12, 0))
        canvas_form.configure(yscrollcommand=scrollbar.set)
        form_frame = ttk.Frame(canvas_form, style="Card.TFrame")
        form_window = canvas_form.create_window((0, 0), window=form_frame, anchor="nw")

        def on_configure(event=None):
            canvas_form.configure(scrollregion=canvas_form.bbox("all"))
            canvas_form.itemconfigure(form_window, width=canvas_form.winfo_width())

        form_frame.bind("<Configure>", on_configure)
        canvas_form.bind("<Configure>", on_configure)
        canvas_form.bind_all("<MouseWheel>", lambda e: canvas_form.yview_scroll(int(-1 * (e.delta / 120)), "units"))

        self._add_template_section(form_frame)
        self._add_logo_section(form_frame)
        self._add_font_section(form_frame)
        self._add_checkbox(form_frame, "Logo altındaki marka yazısını göster", "show_wordmark")
        self._add_checkbox(form_frame, "Belge türü etiketini göster", "show_doc_type_tag")
        self._add_entry(form_frame, "Logo Boyutu (%)", "logo_scale")
        self._add_entry(form_frame, "Marka Yazısı Boyutu (%)", "wordmark_scale")
        self._add_entry(form_frame, "Marka Adı", "brand_name")
        self._add_entry(form_frame, "Belge Türü", "doc_type")
        self._add_entry(form_frame, "Müşteri / Firma", "client_name")
        self._add_entry(form_frame, "Tarih", "proposal_date")
        self._add_entry(form_frame, "Paket", "package_name")
        self._add_entry(form_frame, "Teslim Süresi", "timeline")
        self._add_entry(form_frame, "Fiyat", "price")
        self._add_entry(form_frame, "Geçerlilik", "validity")
        self._add_text(form_frame, "Fiyat Kalemleri (her satır: Açıklama | Tutar)", "price_lines", height=5)
        self._add_entry(form_frame, "Vurucu Başlık", "headline")
        self._add_entry(form_frame, "Vurgu Rengi (HEX)", "accent_hex")
        self._add_entry(form_frame, "1. Sayfa Sol Kutu Başlığı", "page1_left_title")
        self._add_entry(form_frame, "1. Sayfa Sağ Kutu Başlığı", "page1_right_title")
        self._add_entry(form_frame, "2. Sayfa Sol Liste Başlığı", "page2_left_title")
        self._add_entry(form_frame, "2. Sayfa Sağ Üst Başlık", "page2_why_title")
        self._add_entry(form_frame, "2. Sayfa Sağ Orta Başlık", "page2_process_title")
        self._add_entry(form_frame, "2. Sayfa Sağ Alt Başlık", "page2_next_title")
        self._add_text(form_frame, "Kısa Açıklama", "summary", height=5)
        self._add_text(form_frame, "Teslim Modülleri (her satır ayrı)", "scope", height=8)
        self._add_text(form_frame, "Neden Siz?", "why_us", height=6)
        self._add_text(form_frame, "İşleyiş / Süreç", "process", height=6)
        self._add_text(form_frame, "Sonraki Adım", "cta", height=5)

        btn_row = ttk.Frame(form_frame, style="Card.TFrame")
        btn_row.pack(fill="x", pady=(12, 18))
        ttk.Button(btn_row, text="PDF Oluştur", style="Accent.TButton", command=self.generate_pdf).pack(side="left")
        ttk.Button(btn_row, text="JSON Kaydet", command=self.save_json).pack(side="left", padx=10)
        ttk.Button(btn_row, text="JSON Yükle", command=self.load_json).pack(side="left")
        ttk.Button(btn_row, text="Geçmiş", command=self.show_history).pack(side="left", padx=10)
        ttk.Button(btn_row, text="Varsayılana Dön", command=self.reset_form).pack(side="left")

        ttk.Label(right_card, text="Bu sürümde neler değişti", style="Header.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(right_card, text="Logo artık daha baskın; marka yazısı ve belge etiketiyle oranı daha dengeli.", style="Sub.TLabel").grid(row=0, column=0, sticky="e")

        info = tk.Text(
            right_card,
            bg="#0D1424",
            fg="#E6EEFF",
            insertbackground="#E6EEFF",
            relief="flat",
            wrap="word",
            font=("Segoe UI", 11),
            padx=18,
            pady=18,
            spacing2=6,
            spacing3=8,
        )
        info.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        info.insert(
            "1.0",
            "Bu sürümde:\n\n"
            "- Teklif JSON olarak kaydedilir/yüklenir; PDF üretiminde otomatik geçmişe kaydedilir (teklif_gecmisi klasörü).\n"
            "- 'Fiyat Kalemleri' alanına her satıra 'Açıklama | Tutar' yazın; PDF'e kalem kalem tablo olarak girer.\n"
            "- PDF dosya adı müşteri ve pakete göre otomatik önerilir.\n"
            "- Uzun kapsam listesi 2. sayfaya sığmazsa devam sayfaları otomatik eklenir; 'Sayfa X / N' dinamiktir.\n"
            "- Footer'da iletişim bilgisi: info@adakansoftware.com • WhatsApp +90 539 941 65 21\n"
            "- Türkçe karakter destekli sistem fontu otomatik seçilir ve doğrulanır.\n\n"
            "En iyi sonuç için:\n"
            "1) Şeffaf arka planlı yüksek kaliteli logo kullanın\n"
            "2) Logonuzda zaten yazı varsa 'marka yazısını göster' seçeneğini kapatın\n"
            "3) Başlığı kısa ve güçlü tutun\n"
            "4) PDF Oluştur deyin\n"
        )
        info.configure(state="disabled")

    def _add_template_section(self, parent: ttk.Frame) -> None:
        wrapper = ttk.Frame(parent, style="Card.TFrame")
        wrapper.pack(fill="x", pady=(0, 12))
        ttk.Label(wrapper, text="Hazır Paket Şablonu (adakansoftware.com)", style="Sub.TLabel").pack(anchor="w")
        self.template_var = tk.StringVar(value=next(iter(TEMPLATES)))
        combo = ttk.Combobox(
            wrapper,
            textvariable=self.template_var,
            values=list(TEMPLATES.keys()),
            state="readonly",
            font=("Segoe UI", 10),
        )
        combo.pack(fill="x", pady=(8, 0), ipady=6)
        combo.bind("<<ComboboxSelected>>", lambda e: self.apply_template())
        ttk.Label(
            wrapper,
            text="Şablon seçilince fiyat ve kapsam alanları otomatik dolar; müşteri adı, tarih gibi bilgiler korunur.",
            style="Sub.TLabel",
        ).pack(anchor="w", pady=(6, 0))

    def apply_template(self) -> None:
        template = TEMPLATES.get(self.template_var.get(), {})
        if not template:
            return
        preserved = ("client_name", "proposal_date")
        for key, value in template.items():
            if key in preserved:
                continue
            if key in self.vars:
                self.vars[key].set(value)
            elif key in self.text_widgets:
                self.text_widgets[key].delete("1.0", "end")
                self.text_widgets[key].insert("1.0", value)

    def _add_logo_section(self, parent: ttk.Frame) -> None:
        wrapper = ttk.Frame(parent, style="Card.TFrame")
        wrapper.pack(fill="x", pady=(0, 12))
        ttk.Label(wrapper, text="Logo", style="Sub.TLabel").pack(anchor="w")
        row = ttk.Frame(wrapper, style="Card.TFrame")
        row.pack(fill="x", pady=(8, 0))
        self.logo_box = tk.Label(row, text="Logo\nYok", width=20, height=8, bg="#0D1424", fg="#8FA1C7", bd=0)
        self.logo_box.pack(side="left")
        btns = ttk.Frame(row, style="Card.TFrame")
        btns.pack(side="left", padx=14, fill="x", expand=True)
        ttk.Button(btns, text="Logo Seç", command=self.select_logo).pack(anchor="w")
        ttk.Button(btns, text="Logoyu Kaldır", command=self.clear_logo).pack(anchor="w", pady=(10, 0))
        self.logo_label = ttk.Label(btns, text="Henüz logo seçilmedi.", style="Sub.TLabel")
        self.logo_label.pack(anchor="w", pady=(10, 0))

    def _add_font_section(self, parent: ttk.Frame) -> None:
        wrapper = ttk.Frame(parent, style="Card.TFrame")
        wrapper.pack(fill="x", pady=(0, 12))
        ttk.Label(wrapper, text="Marka Fontu (sadece logo altındaki yazı için)", style="Sub.TLabel").pack(anchor="w")
        row = ttk.Frame(wrapper, style="Card.TFrame")
        row.pack(fill="x", pady=(8, 0))
        ttk.Button(row, text="Font Seç", command=self.select_brand_font).pack(side="left")
        ttk.Button(row, text="Fontu Kaldır", command=self.clear_brand_font).pack(side="left", padx=10)
        self.font_label = ttk.Label(row, text="Varsayılan font kullanılacak.", style="Sub.TLabel")
        self.font_label.pack(side="left", padx=8)

    def _add_checkbox(self, parent: ttk.Frame, label: str, key: str) -> None:
        wrapper = ttk.Frame(parent, style="Card.TFrame")
        wrapper.pack(fill="x", pady=(0, 8))
        var = tk.BooleanVar(value=True)
        self.bool_vars[key] = var
        ttk.Checkbutton(wrapper, text=label, variable=var).pack(anchor="w")

    def _add_entry(self, parent: ttk.Frame, label: str, key: str) -> None:
        wrapper = ttk.Frame(parent, style="Card.TFrame")
        wrapper.pack(fill="x", pady=(0, 12))
        ttk.Label(wrapper, text=label, style="Sub.TLabel").pack(anchor="w")
        var = tk.StringVar()
        self.vars[key] = var
        entry = tk.Entry(
            wrapper,
            textvariable=var,
            relief="flat",
            bg="#0D1424",
            fg="#E6EEFF",
            insertbackground="#E6EEFF",
            font=("Segoe UI", 10),
            highlightthickness=1,
            highlightbackground="#24314E",
            highlightcolor="#3B82F6",
            bd=0,
        )
        entry.pack(fill="x", pady=(8, 0), ipady=9)

    def _add_text(self, parent: ttk.Frame, label: str, key: str, height: int) -> None:
        wrapper = ttk.Frame(parent, style="Card.TFrame")
        wrapper.pack(fill="x", pady=(0, 12))
        ttk.Label(wrapper, text=label, style="Sub.TLabel").pack(anchor="w")
        text = tk.Text(
            wrapper,
            height=height,
            relief="flat",
            wrap="word",
            bg="#0D1424",
            fg="#E6EEFF",
            insertbackground="#E6EEFF",
            font=("Segoe UI", 10),
            highlightthickness=1,
            highlightbackground="#24314E",
            highlightcolor="#3B82F6",
            bd=0,
            padx=10,
            pady=10,
        )
        text.pack(fill="x", pady=(8, 0))
        self.text_widgets[key] = text

    def _fill_defaults(self) -> None:
        for key, value in DEFAULTS.items():
            if key in self.vars:
                self.vars[key].set(value)
        for key, var in self.bool_vars.items():
            var.set(bool(DEFAULTS.get(key, True)))
        for key, widget in self.text_widgets.items():
            widget.delete("1.0", "end")
            widget.insert("1.0", DEFAULTS.get(key, ""))
        self.brand_font_path = DEFAULTS.get("brand_font_path", "")
        self.font_label.configure(text=Path(self.brand_font_path).name if self.brand_font_path else "Varsayılan font kullanılacak.")

    def select_logo(self) -> None:
        path = filedialog.askopenfilename(
            title="Logo Seç",
            filetypes=[("Görsel Dosyaları", "*.png;*.jpg;*.jpeg;*.webp;*.bmp;*.svg"), ("Tüm Dosyalar", "*.*")],
        )
        if not path:
            return
        if Path(path).suffix.lower() == ".svg" and svg2rlg is None:
            messagebox.showwarning(
                "SVG Desteklenmiyor",
                "svglib kurulu olmadığı için SVG logo PDF'e eklenemez (AS rozetine düşer).\n\nKurmak için: pip install svglib\nYa da PNG formatlı logo seçin.",
            )
        self.logo_path = path
        self.logo_label.configure(text=Path(path).name)
        try:
            preview_img = Image.open(path) if Path(path).suffix.lower() != ".svg" else None
            if preview_img is not None:
                preview_img.thumbnail((160, 120), Image.LANCZOS)
                self.logo_preview = ImageTk.PhotoImage(preview_img)
                self.logo_box.configure(image=self.logo_preview, text="")
            else:
                self.logo_box.configure(image="", text="SVG\nSeçildi")
        except Exception:
            self.logo_box.configure(image="", text="Ön izleme\nyok")

    def clear_logo(self) -> None:
        self.logo_path = ""
        self.logo_preview = None
        self.logo_box.configure(image="", text="Logo\nYok")
        self.logo_label.configure(text="Henüz logo seçilmedi.")

    def select_brand_font(self) -> None:
        path = filedialog.askopenfilename(
            title="Marka Fontu Seç",
            filetypes=[("Font Dosyaları", "*.ttf;*.otf"), ("Tüm Dosyalar", "*.*")],
        )
        if not path:
            return
        self.brand_font_path = path
        self.font_label.configure(text=Path(path).name)

    def clear_brand_font(self) -> None:
        self.brand_font_path = ""
        self.font_label.configure(text="Varsayılan font kullanılacak.")

    def collect_data(self) -> ProposalData:
        values = {k: v.get().strip() for k, v in self.vars.items()}
        for key, widget in self.text_widgets.items():
            values[key] = widget.get("1.0", "end").strip()
        for key, var in self.bool_vars.items():
            values[key] = bool(var.get())
        return ProposalData(**values, logo_path=self.logo_path, brand_font_path=self.brand_font_path)

    def fill_from_data(self, data: ProposalData) -> None:
        payload = data.to_json_dict()
        for key, value in payload.items():
            if key in ("logo_path", "brand_font_path"):
                continue
            if key in self.vars:
                self.vars[key].set(str(value))
            elif key in self.bool_vars:
                self.bool_vars[key].set(bool(value))
            elif key in self.text_widgets:
                self.text_widgets[key].delete("1.0", "end")
                self.text_widgets[key].insert("1.0", str(value))
        self.logo_path = data.logo_path or ""
        self.logo_label.configure(text=Path(self.logo_path).name if self.logo_path else "Henüz logo seçilmedi.")
        if self.logo_path and Path(self.logo_path).suffix.lower() != ".svg":
            try:
                preview_img = Image.open(self.logo_path)
                preview_img.thumbnail((160, 120), Image.LANCZOS)
                self.logo_preview = ImageTk.PhotoImage(preview_img)
                self.logo_box.configure(image=self.logo_preview, text="")
            except Exception:
                self.logo_box.configure(image="", text="Ön izleme\nyok")
        else:
            self.logo_preview = None
            self.logo_box.configure(
                image="",
                text="SVG\nSeçildi" if self.logo_path.endswith(".svg") else "Logo\nYok",
            )
        self.brand_font_path = data.brand_font_path or ""
        self.font_label.configure(
            text=Path(self.brand_font_path).name if self.brand_font_path else "Varsayılan font kullanılacak."
        )
        self.template_var.set(next(iter(TEMPLATES)))

    def save_json(self) -> None:
        data = self.collect_data()
        target = filedialog.asksaveasfilename(
            title="Teklif JSON Kaydet",
            defaultextension=".json",
            filetypes=[("JSON Dosyası", "*.json")],
            initialfile=f"{sanitize_filename(data.client_name or 'teklif')}_teklif.json",
        )
        if not target:
            return
        try:
            Path(target).write_text(
                json.dumps(data.to_json_dict(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            messagebox.showinfo("Hazır", f"JSON kaydedildi:\n\n{target}")
        except Exception as exc:
            messagebox.showerror("Hata", f"JSON kaydedilemedi.\n\n{exc}")

    def load_json(self) -> None:
        path = filedialog.askopenfilename(
            title="Teklif JSON Yükle",
            filetypes=[("JSON Dosyası", "*.json"), ("Tüm Dosyalar", "*.*")],
        )
        if not path:
            return
        try:
            data = load_quote_json(Path(path))
        except Exception as exc:
            messagebox.showerror("Hata", f"JSON yüklenemedi.\n\n{exc}")
            return
        self.fill_from_data(data)
        messagebox.showinfo("Hazır", f"Yüklendi:\n\n{data.client_name} - {data.package_name}")

    def show_history(self) -> None:
        history = list_quote_history()
        win = tk.Toplevel(self)
        win.title("Teklif Geçmişi")
        win.geometry("640x480")
        win.configure(bg="#0B1020")
        ttk.Label(win, text=f"Kayıtlı teklifler ({HISTORY_DIR})", style="Sub.TLabel", background="#0B1020").pack(anchor="w", padx=14, pady=(12, 6))
        if not history:
            ttk.Label(win, text="Henüz kayıtlı teklif yok. PDF ürettiğinizde otomatik kaydedilir.", style="Sub.TLabel", background="#0B1020").pack(anchor="w", padx=14)
            return
        listbox = tk.Listbox(
            win,
            bg="#0D1424",
            fg="#E6EEFF",
            selectbackground="#3B82F6",
            relief="flat",
            font=("Segoe UI", 10),
            highlightthickness=0,
        )
        listbox.pack(fill="both", expand=True, padx=14, pady=(0, 12))

        entries: list[Path] = []
        for path in history:
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                continue
            saved_at = payload.get("saved_at", "")
            display = f"{saved_at}  •  {payload.get('client_name', '?')}  •  {payload.get('package_name', '?')}  •  {payload.get('price', '')}"
            entries.append(path)
            listbox.insert("end", display)

        def on_double(event=None):
            selection = listbox.curselection()
            if not selection:
                return
            try:
                data = load_quote_json(entries[selection[0]])
            except Exception as exc:
                messagebox.showerror("Hata", f"Teklif yüklenemedi.\n\n{exc}", parent=win)
                return
            self.fill_from_data(data)
            win.destroy()

        listbox.bind("<Double-Button-1>", on_double)
        ttk.Button(win, text="Seçili Teklifi Yükle", command=on_double).pack(anchor="w", padx=14, pady=(0, 12))

    def reset_form(self) -> None:
        self._fill_defaults()
        self.clear_logo()

    def generate_pdf(self) -> None:
        data = self.collect_data()
        target = filedialog.asksaveasfilename(
            title="PDF Kaydet",
            defaultextension=".pdf",
            filetypes=[("PDF Dosyası", "*.pdf")],
            initialfile=suggest_pdf_filename(data),
        )
        if not target:
            return
        try:
            build_pdf(data, target)
            try:
                history_path = save_quote_history(data)
                messagebox.showinfo(
                    "Hazır",
                    f"PDF oluşturuldu:\n\n{target}\n\nTeklif geçmişe kaydedildi:\n{history_path.name}",
                )
            except Exception:
                messagebox.showinfo("Hazır", f"PDF oluşturuldu:\n\n{target}")
        except Exception as exc:
            messagebox.showerror("Hata", f"PDF oluşturulamadı.\n\n{exc}")



def run_demo(output_path: str, brand_font_path: str = "", logo_path: str = "") -> None:
    demo = ProposalData(**DEFAULTS)
    if brand_font_path:
        demo.brand_font_path = brand_font_path
    if logo_path:
        demo.logo_path = logo_path
    build_pdf(demo, output_path)



def main() -> None:
    parser = argparse.ArgumentParser(description="Premium web sistemleri PDF oluşturucu")
    parser.add_argument("--demo-output", help="GUI açmadan örnek PDF üret")
    parser.add_argument("--demo-font", help="Örnek PDF için kullanılacak marka fontu")
    parser.add_argument("--demo-logo", help="Örnek PDF için kullanılacak logo")
    args = parser.parse_args()

    if args.demo_output:
        run_demo(args.demo_output, args.demo_font or "", args.demo_logo or "")
        return

    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
