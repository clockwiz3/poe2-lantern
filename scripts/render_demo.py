from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("image", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--height", type=int, default=1440, help="game resolution height of the screenshot")
    ap.add_argument("--threshold", default=None, help="override thresholds.highlight, e.g. '10 chaos'")
    args = ap.parse_args()

    import cv2
    from PySide6.QtGui import QGuiApplication, QImage, QPainter

    from ritual.config import load_settings
    from ritual.config.settings import parse_amount
    from ritual.detect import FavoursDetector
    from ritual.detect.items import ItemRecognizer
    from ritual.overlay.paint import paint_highlights
    from ritual.prices import NinjaClient, PriceBook
    from ritual.tracker import Tracker

    settings = load_settings(ROOT / "config.yaml")
    if args.threshold is not None:
        settings.highlight = parse_amount(args.threshold)
    cache = ROOT / "cache" / "prices.json"
    book = PriceBook.load(cache)
    if book is None:
        book = PriceBook.fetch(NinjaClient(cache_dir=ROOT / "cache" / "ninja"), settings.league)
        book.save(cache)

    frame = cv2.imread(str(args.image))
    tracker = Tracker(FavoursDetector(args.height),
                      ItemRecognizer(), settings, lambda: book)
    highlights = tracker.update(frame) or []
    for h in highlights:
        print(f"{h.label:>10}  {h.name}")

    app = QGuiApplication.instance() or QGuiApplication(sys.argv)
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    img = QImage(rgb.data, rgb.shape[1], rgb.shape[0], rgb.strides[0], QImage.Format.Format_RGB888).copy()
    p = QPainter(img)
    paint_highlights(p, highlights)
    p.end()
    img.save(str(args.out))
    print(f"saved {args.out} (prices {book.age_minutes:.0f} min old)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
