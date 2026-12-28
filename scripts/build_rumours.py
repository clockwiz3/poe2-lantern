import io
import sys
import urllib.parse
import urllib.request
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ritual.detect.rumours import (LANGUAGES, MIN_LEAD, MIN_SCORE, Samples, body, load_rumours, shape,
                                   words_of)
from ritual.paths import RUMOUR_DIR

FONTS = {
    "en": ["Merienda", "Schoolbell", "Delicious Handrawn", "Caveat Brush", "Neucha", "Sriracha", "Handlee",
           "Caveat", "Marck Script", "Kalam", "Playpen Sans", "Shantell Sans", "Itim", "Gochi Hand",
           "Mansalva", "Patrick Hand", "Nanum Pen Script", "Mali", "Shadows Into Light", "Covered By Your Grace"],
    "ru": ["Caveat", "Neucha", "Marck Script", "Bad Script", "Pangolin", "Merienda", "Klee One", "Mansalva",
           "Playpen Sans", "Shantell Sans", "Balsamiq Sans", "Yomogi", "Zen Kurenaido", "Kelly Slab", "Underdog",
           "Amatic SC"],
}
LINE_HEIGHT = 30


def download(name: str, letters: str) -> bytes:
    query = urllib.parse.urlencode({"family": name, "text": letters})
    css = urllib.request.urlopen(f"https://fonts.googleapis.com/css?{query}").read().decode()
    return urllib.request.urlopen(css.split("url(")[1].split(")")[0]).read()


def write(font: ImageFont.FreeTypeFont, text: str) -> np.ndarray:
    page = Image.new("L", (1800, 200), 0)
    ImageDraw.Draw(page).text((60, 50), text, font=font, fill=255)
    image = np.array(page)
    ys, xs = np.where(image > 0)
    image = image[ys.min() - 3 : ys.max() + 3, xs.min() - 3 : xs.max() + 3]
    k = LINE_HEIGHT / 45
    small = cv2.resize(image, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    return body(small.astype(np.float32) / 255)


def samples(shapes: list, text: str) -> Samples:
    return Samples(words_of(text), np.stack([s.image for s in shapes]), np.stack([s.widths for s in shapes]),
                   np.array([s.aspect for s in shapes], np.float32))


def self_test(language: str, masks: dict, shapes: dict) -> None:
    texts = list(shapes)
    right = wrong = 0
    for font in masks:
        others = {t: samples([s for f, s in shapes[t].items() if f != font], t) for t in texts}
        for text in texts:
            (first, best), (second, _) = sorted(
                ((others[t].score(masks[font][text]), t) for t in texts), reverse=True)[:2]
            if first >= MIN_SCORE and first - second >= MIN_LEAD:
                right += best == text
                wrong += best != text
    total = len(masks) * len(texts)
    print(f"{language}: a font left out is read right {right}, wrong {wrong}, not sure {total - right - wrong}")


def main() -> None:
    data = {}
    for language in LANGUAGES:
        texts = [getattr(r, language) for r in load_rumours()]
        letters = "".join(sorted(set("".join(texts))))
        masks, shapes = {}, {t: {} for t in texts}
        for name in FONTS[language]:
            font = ImageFont.truetype(io.BytesIO(download(name, letters)), 60)
            written = {t: write(font, t) for t in texts}
            found = {t: shape(m, words_of(t)) for t, m in written.items()}
            if any(s is None for s in found.values()):
                print(f"{language}: {name} skipped, its words run together")
                continue
            masks[name] = written
            for t in texts:
                shapes[t][name] = found[t]
        self_test(language, masks, shapes)
        for i, t in enumerate(texts):
            s = samples(list(shapes[t].values()), t)
            data[f"{language}{i}_images"] = np.round(s.images / np.abs(s.images).max() * 127).astype(np.int8)
            data[f"{language}{i}_widths"] = s.widths.astype(np.float32)
            data[f"{language}{i}_aspects"] = s.aspects
    np.savez_compressed(RUMOUR_DIR / "shapes.npz", **data)


if __name__ == "__main__":
    main()
