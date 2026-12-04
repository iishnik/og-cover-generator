"""Configuration: one TOML file, every field optional.

Paths in the config are resolved relative to the config file, so a project can keep
``og.toml`` next to its content and run the tool from anywhere.
"""
from __future__ import annotations

import hashlib
import json
import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path

Color = tuple[int, int, int]


@dataclass
class Fonts:
    """Font files. Nothing is bundled: point these at fonts you are licensed to use.

    ``bold``/``regular`` are used for left-to-right text, ``rtl_bold``/``rtl_regular``
    for right-to-left languages (they need Arabic or Hebrew glyphs). Missing files fall
    back to Pillow's built-in font, which is fine for tests but has no RTL glyphs.
    """

    bold: str = ""
    regular: str = ""
    rtl_bold: str = ""
    rtl_regular: str = ""
    bold_index: int = 0
    regular_index: int = 0


@dataclass
class Theme:
    width: int = 1200
    height: int = 630
    margin: int = 80
    background: Color = (13, 15, 20)
    ink: Color = (255, 255, 255)
    muted: Color = (160, 166, 180)
    accent: Color = (36, 56, 255)
    glow: Color = (30, 44, 190)
    title_sizes: tuple[int, ...] = (72, 66, 60, 54, 48, 44)
    max_title_lines: int = 3


@dataclass
class Config:
    content_dir: Path = Path("content")
    output_dir: Path = Path("out")
    state_file: Path = Path("og.state.json")
    # "<lang>/<slug>.md" when True; flat "<slug>.md" with lang from frontmatter when False
    lang_subdirs: bool = True
    default_lang: str = "en"
    rtl_langs: tuple[str, ...] = ("ar", "he", "fa", "ur")
    brand: str = ""
    footer: str = ""
    labels: dict[str, str] = field(default_factory=dict)  # section label per language
    fonts: Fonts = field(default_factory=Fonts)
    theme: Theme = field(default_factory=Theme)

    def label(self, lang: str) -> str:
        return self.labels.get(lang, self.labels.get("default", ""))

    def is_rtl(self, lang: str) -> bool:
        return lang.split("-")[0].lower() in self.rtl_langs

    def fingerprint(self) -> str:
        """Hash of everything that changes how a cover looks: a change redraws all covers."""
        data = asdict(self)
        for key in ("content_dir", "output_dir", "state_file"):
            data.pop(key)
        blob = json.dumps(data, sort_keys=True, default=str).encode()
        return hashlib.sha256(blob).hexdigest()[:12]


def _color(value) -> Color:
    if isinstance(value, str):
        v = value.lstrip("#")
        if len(v) != 6:
            raise ValueError(f"color must be #RRGGBB, got {value!r}")
        return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]
    r, g, b = value
    return int(r), int(g), int(b)


def _resolve(base: Path, value: str) -> str:
    if not value:
        return ""
    p = Path(value).expanduser()
    return str(p if p.is_absolute() else (base / p).resolve())


def load(path: str | Path | None) -> Config:
    """Load a config file. ``None`` returns defaults (relative to the current directory)."""
    cfg = Config()
    if path is None:
        return cfg
    path = Path(path)
    base = path.parent.resolve()
    raw = tomllib.loads(path.read_text(encoding="utf-8"))

    for key in ("content_dir", "output_dir", "state_file"):
        if key in raw:
            setattr(cfg, key, Path(_resolve(base, raw[key])))
        else:
            setattr(cfg, key, (base / getattr(cfg, key)).resolve())
    for key in ("lang_subdirs", "default_lang", "brand", "footer"):
        if key in raw:
            setattr(cfg, key, raw[key])
    if "rtl_langs" in raw:
        cfg.rtl_langs = tuple(raw["rtl_langs"])
    cfg.labels = dict(raw.get("labels", {}))

    fonts = raw.get("fonts", {})
    for key in ("bold", "regular", "rtl_bold", "rtl_regular"):
        setattr(cfg.fonts, key, _resolve(base, fonts.get(key, "")))
    for key in ("bold_index", "regular_index"):
        setattr(cfg.fonts, key, int(fonts.get(key, 0)))

    theme = raw.get("theme", {})
    for key in ("width", "height", "margin", "max_title_lines"):
        if key in theme:
            setattr(cfg.theme, key, int(theme[key]))
    for key in ("background", "ink", "muted", "accent", "glow"):
        if key in theme:
            setattr(cfg.theme, key, _color(theme[key]))
    if "title_sizes" in theme:
        sizes = tuple(int(s) for s in theme["title_sizes"])
        if not sizes:
            raise ValueError("theme.title_sizes must not be empty")
        cfg.theme.title_sizes = sizes
    return cfg
