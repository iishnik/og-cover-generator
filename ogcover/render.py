"""Draw one 1200x630 social cover (Open Graph / Twitter card) with Pillow."""
from __future__ import annotations

import logging
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, features

from .config import Config

log = logging.getLogger("ogcover")

ELLIPSIS = "…"
LINE_HEIGHT = 1.16          # title line height as a share of font size
GLOW_RADIUS = 420           # px, soft accent glow in the top corner
GLOW_STEP = 12
GLOW_ALPHA = 70
LOGO = 56                   # px, square brand mark
BRAND_SIZE, LABEL_SIZE, FOOTER_SIZE = 34, 26, 26


class RtlUnavailable(RuntimeError):
    """RTL cover requested but there is no shaping engine (raqm) or no RTL font."""


def has_raqm() -> bool:
    return bool(features.check("raqm"))


@lru_cache(maxsize=64)
def _font(path: str, index: int, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if path and Path(path).is_file():
        kw = {"layout_engine": ImageFont.Layout.RAQM} if has_raqm() else {}
        return ImageFont.truetype(path, size, index=index, **kw)
    if path:
        log.warning("font not found: %s (using Pillow's built-in font)", path)
    return ImageFont.load_default(size=size)


class Renderer:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.t = cfg.theme

    # ---- fonts -------------------------------------------------------------
    def fonts(self, rtl: bool) -> tuple[tuple[str, int], tuple[str, int]]:
        f = self.cfg.fonts
        if rtl:
            if not has_raqm():
                raise RtlUnavailable("Pillow was built without libraqm: install fribidi/harfbuzz (see README)")
            if not (f.rtl_bold and Path(f.rtl_bold).is_file()):
                raise RtlUnavailable("fonts.rtl_bold is not set or the file is missing")
            regular = f.rtl_regular if f.rtl_regular and Path(f.rtl_regular).is_file() else f.rtl_bold
            return (f.rtl_bold, 0), (regular, 0)
        return (f.bold, f.bold_index), (f.regular or f.bold, f.regular_index if f.regular else f.bold_index)

    # ---- layout ------------------------------------------------------------
    @staticmethod
    def _width(d: ImageDraw.ImageDraw, text: str, font, rtl: bool) -> float:
        kw = {"direction": "rtl"} if rtl and has_raqm() else {}
        return d.textlength(text, font=font, **kw)

    def wrap(self, d: ImageDraw.ImageDraw, title: str, font_spec: tuple[str, int], rtl: bool):
        """Pick the largest size that fits ``max_title_lines``; clip with an ellipsis otherwise.

        Returns (font, size, lines).
        """
        max_w = self.t.width - 2 * self.t.margin
        words = title.split()
        lines: list[str] = []
        for size in self.t.title_sizes:
            font = _font(font_spec[0], font_spec[1], size)
            lines = self._greedy(d, words, font, max_w, rtl)
            if len(lines) <= self.t.max_title_lines:
                return font, size, lines
        lines = lines[: self.t.max_title_lines]
        last = lines[-1]
        while last and self._width(d, last + ELLIPSIS, font, rtl) > max_w:
            last = last[:-1].rstrip()
        lines[-1] = last + ELLIPSIS
        return font, size, lines

    def _greedy(self, d, words: list[str], font, max_w: int, rtl: bool) -> list[str]:
        lines: list[str] = []
        cur = ""
        for word in words:
            # a single word wider than the line is split by characters
            while self._width(d, word, font, rtl) > max_w and len(word) > 1:
                cut = len(word)
                while cut > 1 and self._width(d, word[:cut], font, rtl) > max_w:
                    cut -= 1
                if cur:
                    lines.append(cur)
                    cur = ""
                lines.append(word[:cut])
                word = word[cut:]
            candidate = f"{cur} {word}".strip()
            if self._width(d, candidate, font, rtl) <= max_w:
                cur = candidate
            else:
                lines.append(cur)
                cur = word
        if cur:
            lines.append(cur)
        return lines or [""]

    # ---- drawing -----------------------------------------------------------
    def _text(self, d, xy_anchor_x: float, y: float, text: str, font, fill, rtl: bool, align_right: bool):
        """Draw text starting at x (align_right=False) or ending at x (align_right=True)."""
        w = self._width(d, text, font, rtl)
        x = xy_anchor_x - w if align_right else xy_anchor_x
        kw = {"direction": "rtl"} if rtl and has_raqm() else {}
        d.text((x, y), text, font=font, fill=fill, **kw)

    def render(self, title: str, lang: str, out: Path) -> Path:
        t, cfg = self.t, self.cfg
        rtl = cfg.is_rtl(lang)
        bold_spec, reg_spec = self.fonts(rtl)
        latin_bold = (cfg.fonts.bold, cfg.fonts.bold_index)
        latin_reg = (cfg.fonts.regular or cfg.fonts.bold, cfg.fonts.regular_index)

        img = Image.new("RGB", (t.width, t.height), t.background)
        self._glow(img, rtl)
        d = ImageDraw.Draw(img)
        left, right = t.margin, t.width - t.margin

        # header: brand mark + name on the reading-start side, section label on the other side
        top = t.margin
        if cfg.brand:
            lx = right - LOGO if rtl else left
            d.rounded_rectangle((lx, top, lx + LOGO, top + LOGO), 14, fill=t.ink)
            d.rounded_rectangle((lx + 20, top + 20, lx + 36, top + 36), 4, fill=t.accent)
            brand_font = _font(*latin_bold, BRAND_SIZE)
            if rtl:
                self._text(d, lx - 22, top + 6, cfg.brand, brand_font, t.ink, False, True)
            else:
                self._text(d, lx + LOGO + 22, top + 6, cfg.brand, brand_font, t.ink, False, False)
        label = cfg.label(lang)
        if label:
            lab_font = _font(*reg_spec, LABEL_SIZE)
            if rtl:
                self._text(d, left, top + 14, label, lab_font, t.muted, True, False)
            else:
                self._text(d, right, top + 14, label, lab_font, t.muted, False, True)

        # title, vertically centred between header and footer
        font, size, lines = self.wrap(d, title, bold_spec, rtl)
        lh = int(size * LINE_HEIGHT)
        y = t.height // 2 + 15 - (len(lines) * lh) // 2
        for line in lines:
            self._text(d, right if rtl else left, y, line, font, t.ink, rtl, rtl)
            y += lh

        # footer: plain text (site, author, date: whatever the project wants)
        if cfg.footer:
            ff = _font(*latin_reg, FOOTER_SIZE)
            fy = t.height - t.margin - FOOTER_SIZE
            self._text(d, right if rtl else left, fy, cfg.footer, ff, t.muted, False, rtl)

        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_name(out.name + ".tmp.png")
        img.save(tmp, optimize=True)
        tmp.replace(out)     # atomic: a half-written cover never reaches the site
        return out

    def _glow(self, img: Image.Image, rtl: bool) -> None:
        t = self.t
        cx = t.margin + 110 if rtl else t.width - t.margin - 110
        cy = 30
        mask = Image.new("L", (t.width, t.height), 0)
        g = ImageDraw.Draw(mask)
        for r in range(GLOW_RADIUS, 0, -GLOW_STEP):
            g.ellipse((cx - r, cy - r, cx + r, cy + r), fill=int(GLOW_ALPHA * (1 - r / GLOW_RADIUS)))
        img.paste(Image.new("RGB", (t.width, t.height), t.glow), (0, 0), mask)
