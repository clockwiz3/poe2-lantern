from __future__ import annotations

from functools import cache
from pathlib import Path

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QFontMetrics, QImage, QPainter, QPen

from .model import Highlight

CANDLE = QColor("#F5B83D")
INK = QColor("#111B1D")
PAPER = QColor("#E9F0EC")
TONES = {
    "S": (CANDLE, INK),
    "A": (QColor("#74C7A5"), INK),
    "B": (QColor("#86CBE6"), INK),
    "C": (QColor("#9DB3B2"), INK),
    "D": (QColor("#47636A"), PAPER),
    "F": (QColor("#FF8F80"), INK),
    "special": (QColor("#C3A6F2"), INK),
}
BORDER = 3.0
TAG_FONT = (14, 12)
FONT_FILE = Path(__file__).parent / "fonts" / "Onest-SemiBold.ttf"


@cache
def _family() -> str:
    names = QFontDatabase.applicationFontFamilies(QFontDatabase.addApplicationFont(str(FONT_FILE)))
    return names[0] if names else "Segoe UI"


def _paint_side_tags(p: QPainter, highlights: list[Highlight], scale: float) -> None:
    font = QFont(_family())
    font.setWeight(QFont.Weight.DemiBold)
    for h in highlights:
        x0, y0, x1, y1 = (v * scale for v in h.tag)
        size = max(TAG_FONT[0], round((y1 - y0) * 0.6))
        font.setPixelSize(size)
        while size > TAG_FONT[1] and QFontMetrics(font).horizontalAdvance(h.label) + 10 > x1 - x0:
            size -= 1
            font.setPixelSize(size)
        width = max(x1 - x0, QFontMetrics(font).horizontalAdvance(h.label) + 10)
        tag = QRectF(x0, y0, width, y1 - y0)
        p.setFont(font)
        p.setPen(Qt.PenStyle.NoPen)
        back, text = TONES.get(h.tone) or ((INK, PAPER) if h.price_only else (CANDLE, INK))
        p.setBrush(back)
        p.drawRoundedRect(tag, 4, 4)
        p.setPen(text)
        p.drawText(tag, Qt.AlignmentFlag.AlignCenter, h.label)


def paint_highlights(p: QPainter, highlights: list[Highlight], scale: float = 1.0) -> None:
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    rects = [QRectF(x0 * scale, y0 * scale, (x1 - x0) * scale, (y1 - y0) * scale)
             for x0, y0, x1, y1 in (h.rect for h in highlights)]
    pen = QPen(CANDLE, BORDER)
    pen.setJoinStyle(Qt.PenJoinStyle.MiterJoin)
    p.setPen(pen)
    p.setBrush(Qt.BrushStyle.NoBrush)
    for h, r in zip(highlights, rects):
        if h.price_only or r.isEmpty():
            continue
        p.drawRect(r.adjusted(BORDER / 2, BORDER / 2, -BORDER / 2, -BORDER / 2))

    _paint_side_tags(p, [h for h in highlights if h.tag], scale)
    items = [(h, r) for h, r in zip(highlights, rects) if not h.tag]
    font = QFont(_family())
    font.setWeight(QFont.Weight.DemiBold)
    font.setPixelSize(14)
    p.setFont(font)
    metrics = p.fontMetrics()
    for h, r in items:
        if h.price_only:
            continue
        w, height = metrics.horizontalAdvance(h.label) + 16, 24
        tag = QRectF(r.right() + 3 - w, r.bottom() + 11 - height, w, height)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(CANDLE)
        p.drawRoundedRect(tag, 4, 4)
        p.setPen(INK)
        p.drawText(tag, Qt.AlignmentFlag.AlignCenter, h.label)

    font.setPixelSize(12)
    p.setFont(font)
    metrics = p.fontMetrics()
    for h, r in items:
        if not h.price_only:
            continue
        w = metrics.horizontalAdvance(h.label) + 8
        tag = QRectF(r.right() - 2 - w, r.top() + 2, w, 18)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(INK)
        p.drawRoundedRect(tag, 3, 3)
        p.setPen(PAPER)
        p.drawText(tag, Qt.AlignmentFlag.AlignCenter, h.label)


def warm_up() -> None:
    image = QImage(64, 64, QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(image)
    paint_highlights(p, [Highlight((0, 0, 64, 64), "0.123456789 div ex c ~"),
                         Highlight((0, 0, 64, 64), "0.123456789 div ex c ~-?↑↓·", tag=(0, 0, 64, 30))])
    p.end()
