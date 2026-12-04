import json
import os
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from ogcover import frontmatter
from ogcover.build import build, find_pages
from ogcover.cli import main
from ogcover.config import Config, load
from ogcover.render import Renderer, RtlUnavailable, has_raqm

# Fonts for the RTL test come from the environment (CI installs Noto); nothing is bundled.
RTL_FONT = os.environ.get("OGCOVER_TEST_RTL_FONT", "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf")


def write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def make_cfg(tmp_path: Path, **kw) -> Config:
    cfg = Config(content_dir=tmp_path / "content", output_dir=tmp_path / "out", state_file=tmp_path / "state.json")
    cfg.brand = "Acme"
    cfg.footer = "acme.example"
    for k, v in kw.items():
        setattr(cfg, k, v)
    return cfg


# ---- frontmatter --------------------------------------------------------------

def test_frontmatter_quotes_and_comments():
    fm = frontmatter.parse('---\ntitle: "Say \\"hi\\""\nsub: \'it\'\'s\'\nn: 3 # count\ntags:\n  - a\n---\nbody')
    assert fm == {"title": 'Say "hi"', "sub": "it's", "n": "3"}


def test_frontmatter_missing_block_and_crlf():
    assert frontmatter.parse("no frontmatter here") == {}
    assert frontmatter.parse("---\r\ntitle: Win\r\n---\r\n")["title"] == "Win"


def test_frontmatter_ignores_block_scalars():
    assert "summary" not in frontmatter.parse("---\nsummary: |\n  long text\ntitle: T\n---\n")


# ---- discovery -------------------------------------------------------------------

def test_find_pages_skips_drafts_and_untitled(tmp_path):
    cfg = make_cfg(tmp_path)
    write(cfg.content_dir / "en/a.md", "---\ntitle: A\n---\n")
    write(cfg.content_dir / "en/b.md", "---\ntitle: B\ndraft: true\n---\n")
    write(cfg.content_dir / "en/c.md", "---\ndescription: no title\n---\n")
    write(cfg.content_dir / "en/_partial.md", "---\ntitle: hidden\n---\n")
    write(cfg.content_dir / "de/nested/d.md", "---\ntitle: D\n---\n")
    pages = {(p.lang, p.slug) for p in find_pages(cfg)}
    assert pages == {("en", "a"), ("de", "nested/d")}


def test_flat_layout_uses_frontmatter_lang(tmp_path):
    cfg = make_cfg(tmp_path, lang_subdirs=False, default_lang="en")
    write(cfg.content_dir / "x.md", "---\ntitle: X\nlang: fr\n---\n")
    write(cfg.content_dir / "y.md", "---\ntitle: Y\n---\n")
    assert {(p.lang, p.slug) for p in find_pages(cfg)} == {("fr", "x"), ("en", "y")}


def test_missing_content_dir_is_an_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        build(make_cfg(tmp_path))


# ---- build -----------------------------------------------------------------------

def test_build_draws_then_skips_then_redraws_on_change(tmp_path):
    cfg = make_cfg(tmp_path)
    src = write(cfg.content_dir / "en/post.md", "---\ntitle: First title\n---\n")
    r1 = build(cfg)
    assert r1.made == ["en/post"]
    png = cfg.output_dir / "en/post.png"
    with Image.open(png) as im:
        assert im.size == (1200, 630)

    assert build(cfg).skipped == ["en/post"]          # unchanged: no redraw

    write(src, "---\ntitle: Second title\n---\n")
    assert build(cfg).made == ["en/post"]             # title changed

    cfg.theme.accent = (255, 0, 0)
    assert build(cfg).made == ["en/post"]             # design changed

    png.unlink()
    assert build(cfg).made == ["en/post"]             # output deleted
    assert build(cfg, force=True).made == ["en/post"]
    assert json.loads(cfg.state_file.read_text())["en/post"]


def test_dry_run_writes_nothing(tmp_path):
    cfg = make_cfg(tmp_path)
    write(cfg.content_dir / "en/post.md", "---\ntitle: T\n---\n")
    assert build(cfg, dry_run=True).made == ["en/post"]
    assert not cfg.output_dir.exists() and not cfg.state_file.exists()


def test_corrupt_state_redraws(tmp_path):
    cfg = make_cfg(tmp_path)
    write(cfg.content_dir / "en/post.md", "---\ntitle: T\n---\n")
    write(cfg.state_file, "{not json")
    assert build(cfg).made == ["en/post"]


# ---- layout ----------------------------------------------------------------------

def test_long_title_is_clipped_to_max_lines(tmp_path):
    cfg = make_cfg(tmp_path)
    r = Renderer(cfg)
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    _, size, lines = r.wrap(d, "word " * 200, ("", 0), rtl=False)
    assert len(lines) == cfg.theme.max_title_lines
    assert size == cfg.theme.title_sizes[-1]
    assert lines[-1].endswith("…")


def test_unbreakable_word_is_split(tmp_path):
    r = Renderer(make_cfg(tmp_path))
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    font, _, lines = r.wrap(d, "x" * 120, ("", 0), rtl=False)
    max_w = r.t.width - 2 * r.t.margin
    assert all(d.textlength(line.rstrip("…"), font=font) <= max_w for line in lines)


def test_short_title_uses_largest_size(tmp_path):
    r = Renderer(make_cfg(tmp_path))
    d = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    _, size, lines = r.wrap(d, "Short", ("", 0), rtl=False)
    assert size == r.t.title_sizes[0] and lines == ["Short"]


# ---- RTL -------------------------------------------------------------------------

def test_rtl_without_font_fails_cleanly(tmp_path):
    cfg = make_cfg(tmp_path)
    write(cfg.content_dir / "ar/p.md", '---\ntitle: "مرحبا"\n---\n')
    report = build(cfg)
    assert "ar/p" in report.failed and report.made == []


@pytest.mark.skipif(not has_raqm(), reason="Pillow built without libraqm")
@pytest.mark.skipif(not Path(RTL_FONT).is_file(), reason="no Arabic font installed")
def test_rtl_cover_is_drawn_right_aligned(tmp_path):
    cfg = make_cfg(tmp_path, brand="", footer="", labels={})
    cfg.fonts.rtl_bold = RTL_FONT
    out = Renderer(cfg).render("مرحبا بالعالم", "ar", tmp_path / "ar.png")
    with Image.open(out) as im:
        px = im.convert("L").load()
        w, h = im.size
        ink = [x for x in range(w) for y in range(h // 2 - 40, h // 2 + 60, 4) if px[x, y] > 200]
    assert ink, "title was not drawn"
    assert min(ink) > w // 2, "RTL title should sit on the right half"


def test_rtl_lang_detection():
    cfg = Config()
    assert cfg.is_rtl("ar") and cfg.is_rtl("he-IL") and not cfg.is_rtl("en")


def test_rtl_requires_font(tmp_path):
    with pytest.raises(RtlUnavailable):
        Renderer(make_cfg(tmp_path)).fonts(rtl=True)


# ---- config + CLI ----------------------------------------------------------------

def test_config_resolves_paths_relative_to_file(tmp_path):
    write(tmp_path / "site/og.toml", 'content_dir = "posts"\nbrand = "B"\n[theme]\naccent = "#FF0000"\n'
                                     '[fonts]\nbold = "fonts/b.ttf"\n')
    cfg = load(tmp_path / "site/og.toml")
    assert cfg.content_dir == (tmp_path / "site/posts").resolve()
    assert cfg.fonts.bold == str((tmp_path / "site/fonts/b.ttf").resolve())
    assert cfg.theme.accent == (255, 0, 0) and cfg.brand == "B"


def test_bad_color_rejected(tmp_path):
    write(tmp_path / "og.toml", '[theme]\nink = "#FFF"\n')
    with pytest.raises(ValueError):
        load(tmp_path / "og.toml")


def test_cli_single_title(tmp_path):
    out = tmp_path / "one.png"
    assert main(["--title", "Hello world", "-o", str(out)]) == 0
    assert out.exists()


def test_cli_example_config_runs(tmp_path, capsys):
    example = Path(__file__).resolve().parent.parent / "examples/og.toml"
    text = example.read_text(encoding="utf-8").replace('"out/', f'"{tmp_path.as_posix()}/')
    text = text.replace('content_dir = "content"', f'content_dir = "{(example.parent / "content").as_posix()}"')
    cfg = write(tmp_path / "og.toml", text)
    code = main(["-c", str(cfg)])
    assert "drawn" in capsys.readouterr().out
    assert (tmp_path / "og/en/shipping-static-sites.png").exists()
    assert not (tmp_path / "og/en/draft-post.png").exists()
    assert code in (0, 1)   # 1 only when the Arabic font is missing on this machine
