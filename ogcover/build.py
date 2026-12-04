"""Walk a content folder and (re)draw covers that are new or changed."""
from __future__ import annotations

import hashlib
import json
import logging
import os
from dataclasses import dataclass, field
from pathlib import Path

from . import frontmatter
from .config import Config
from .render import Renderer, RtlUnavailable

log = logging.getLogger("ogcover")


@dataclass
class Page:
    lang: str
    slug: str
    title: str


@dataclass
class Report:
    made: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)

    def summary(self) -> str:
        return f"ogcover: {len(self.made)} drawn, {len(self.skipped)} unchanged, {len(self.failed)} failed"


def find_pages(cfg: Config) -> list[Page]:
    """Published pages with a title. Drafts and files without a title are skipped."""
    root = cfg.content_dir
    if not root.is_dir():
        raise FileNotFoundError(f"content_dir does not exist: {root}")
    pages = []
    for path in sorted(root.rglob("*.md")):
        rel = path.relative_to(root)
        if any(part.startswith((".", "_")) for part in rel.parts):
            continue
        fm = frontmatter.read(path)
        if frontmatter.is_true(fm.get("draft")) or not fm.get("title", "").strip():
            continue
        if cfg.lang_subdirs and len(rel.parts) > 1:
            lang = rel.parts[0]
            slug = Path(*rel.parts[1:]).with_suffix("").as_posix()
        else:
            lang = fm.get("lang") or cfg.default_lang
            slug = rel.with_suffix("").as_posix()
        pages.append(Page(lang=lang, slug=slug, title=" ".join(fm["title"].split())))
    return pages


def _signature(cfg: Config, page: Page) -> str:
    blob = f"{cfg.fingerprint()}|{page.lang}|{page.title}|{cfg.label(page.lang)}".encode()
    return hashlib.sha256(blob).hexdigest()[:16]


def _load_state(path: Path) -> dict[str, str]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except ValueError:
        log.warning("state file is not valid JSON, redrawing everything: %s", path)
        return {}


def _save_state(path: Path, state: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def output_path(cfg: Config, page: Page) -> Path:
    return cfg.output_dir / page.lang / f"{page.slug}.png"


def build(cfg: Config, force: bool = False, dry_run: bool = False) -> Report:
    state = {} if force else _load_state(cfg.state_file)
    renderer = Renderer(cfg)
    report = Report()
    for page in find_pages(cfg):
        key = f"{page.lang}/{page.slug}"
        sig = _signature(cfg, page)
        dst = output_path(cfg, page)
        if state.get(key) == sig and dst.exists():
            report.skipped.append(key)
            continue
        if dry_run:
            report.made.append(key)
            continue
        try:
            renderer.render(page.title, page.lang, dst)
        except RtlUnavailable as err:
            report.failed[key] = str(err)
            log.warning("%s: %s", key, err)
            continue
        state[key] = sig
        report.made.append(key)
    if not dry_run:
        _save_state(cfg.state_file, state)
    return report
