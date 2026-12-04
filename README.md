# ogcover

Social cover images (Open Graph / Twitter cards, 1200×630) for every Markdown page in a static site, generated from frontmatter. Left-to-right and right-to-left languages. Only new or changed pages are redrawn.

| English | Arabic (RTL) |
|---|---|
| ![English cover](docs/example-en.png) | ![Arabic cover](docs/example-ar.png) |

## The problem

Most static sites ship one `og.png` for every article. In a chat preview, a social feed or an AI answer card, every link then looks the same, and nobody can tell your posts apart. Designing covers by hand does not scale past a few dozen pages, and hosted image APIs add a runtime dependency and a bill to a site that is otherwise just files.

## How it works

1. Walks `content_dir` for `*.md` files (`<lang>/<slug>.md`, or a flat folder with `lang:` in frontmatter).
2. Reads `title` from the frontmatter. Pages with `draft: true` or without a title are skipped.
3. Computes a signature from the title, the section label and the whole design config. If the signature matches the state file and the PNG exists, the page is skipped. Change a title or a color and only the affected covers are redrawn.
4. Picks the largest title size that fits in three lines; very long titles get an ellipsis, very long words are split.
5. For RTL languages (`ar`, `he`, `fa`, `ur` by default) the layout is mirrored and text is shaped with libraqm, so Arabic letters join correctly.
6. Writes `<output_dir>/<lang>/<slug>.png` atomically (temp file, then rename), so a deploy never picks up a half-written image.

Fonts are not bundled. You point the config at font files you are licensed to use; if a font is missing, Pillow's built-in font is used for LTR text, and RTL pages are reported as failed rather than drawn with broken glyphs.

## Quickstart (1 minute)

```bash
pip install git+https://github.com/iishnik/og-cover-generator
cd your-site
cat > og.toml <<'TOML'
content_dir = "src/content/blog"
output_dir = "public/og"
state_file = ".og-state.json"
brand = "My Site"
footer = "example.com"
[fonts]
bold = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
TOML
ogcover -c og.toml -v
```

Then use `/og/<lang>/<slug>.png` as `og:image` in your page template. Run `ogcover` before your build (for example as a `prebuild` script); unchanged pages cost nothing.

One cover without a content folder:

```bash
ogcover --title "Hello, world" -o hello.png
```

## Config

Every key is optional. See [`examples/og.toml`](examples/og.toml) for the full list: content layout, RTL languages, section labels per language, fonts (with `.ttc` index), colors and size of the canvas.

| Key | Default | Meaning |
|---|---|---|
| `content_dir` | `content` | Markdown root, relative to the config file |
| `output_dir` | `out` | Where PNGs go |
| `state_file` | `og.state.json` | Incremental state; keep it outside your public folder |
| `lang_subdirs` | `true` | `<lang>/<slug>.md` layout; `false` reads `lang:` from frontmatter |
| `rtl_langs` | `ar, he, fa, ur` | Languages drawn right-to-left |
| `brand`, `footer` | empty | Header and footer text |
| `[labels]` | empty | Section label per language, `default` as fallback |
| `[fonts]` | built-in | `bold`, `regular`, `rtl_bold`, `rtl_regular`, `bold_index`, `regular_index` |
| `[theme]` | dark | `width`, `height`, `margin`, colors as `#RRGGBB`, `title_sizes`, `max_title_lines` |

## RTL setup

Pillow needs libraqm (with FriBiDi and HarfBuzz) to shape Arabic and Hebrew. The official wheels include raqm; on Linux you may also need `apt install libfribidi0`. Check with:

```bash
python -c "from PIL import features; print(features.check('raqm'))"
```

## Exit codes

`0` all covers drawn or unchanged, `1` some covers failed (listed on stderr), `2` bad config or missing content folder.

## Development

```bash
pip install -e ".[test]"
pytest -q
```

The RTL rendering test runs when raqm and an Arabic font are present (`OGCOVER_TEST_RTL_FONT` overrides the font path).

## Background

I wrote the first version for a multilingual site (four languages including Arabic) whose articles are published by an automated pipeline: new articles had to get their own cover without anyone opening a design tool. This is the generalized version.

## License

MIT
