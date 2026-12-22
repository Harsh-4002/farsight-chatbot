"""ORCHESTRATE: extract -> save raw -> transform -> live-page fallback -> save processed -> report."""
import html
import json
from pathlib import Path
from typing import Optional

from app.config import settings
from app.ingestion.cleaner import (
    drop_repeated_lines,
    extract_footer_html,
    extract_main_html,
    html_to_text,
)
from app.ingestion.wp_client import WordPressClient
from app.logger import get_logger
from app.models import Document

log = get_logger(__name__)
MIN_WORDS = 50  # below this, content probably lives in the theme template


def _save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _fetch_live_html(client: WordPressClient, url: str, name: str) -> str:
    """Fetch a rendered page and keep an untouched copy in the raw layer."""
    page_html = client.fetch_html(url)
    path = settings.raw_dir / "html" / f"{name}.html"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page_html, encoding="utf-8")
    return page_html


def load_image_text() -> dict[str, str]:
    """Hand-written transcriptions of infographic images (data/manual/image_text.json)."""
    path = settings.image_text_file
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def to_document(item: dict, post_type: str, image_text: Optional[dict[str, str]] = None) -> Document:
    return Document(
        id=f"{post_type}-{item['id']}",
        source_type=post_type,
        title=html.unescape(item["title"]["rendered"]).strip(),
        url=item["link"],
        modified=item["modified"],
        text=html_to_text(item["content"]["rendered"], image_text),
    )


def _fill_from_live_page(
    doc: Document, client: WordPressClient, image_text: Optional[dict[str, str]] = None
) -> Document:
    """REST content too thin? Rebuild the text from the rendered page instead."""
    if doc.word_count >= MIN_WORDS:
        return doc
    page_html = _fetch_live_html(client, doc.url, doc.id)
    text = drop_repeated_lines(html_to_text(extract_main_html(page_html), image_text))
    if len(text.split()) <= doc.word_count:
        return doc
    log.info("fallback: %s %d -> %d words", doc.title, doc.word_count, len(text.split()))
    return doc.model_copy(update={"text": text})


def _contact_document(client: WordPressClient) -> Document:
    """Site footer (offices, phones, emails, careers) as its own document."""
    page_html = _fetch_live_html(client, settings.contact_url, "site-contact")
    return Document(
        id="site-contact",
        source_type="site",
        title="Contact Us - Offices & Careers",
        url=settings.contact_url,
        modified="",
        text=html_to_text(extract_footer_html(page_html)),
    )


def run_ingestion() -> list[Document]:
    client = WordPressClient()
    image_text = load_image_text()
    docs: list[Document] = []

    for post_type in settings.wp_post_types:
        log.info("Fetching %s ...", post_type)
        items = client.fetch_all(post_type)
        _save_json(settings.raw_dir / f"{post_type}.json", items)   # raw layer: untouched
        docs.extend(to_document(i, post_type, image_text) for i in items)

    docs = [_fill_from_live_page(d, client, image_text) for d in docs]
    docs.append(_contact_document(client))

    dropped = [d for d in docs if d.word_count < MIN_WORDS]         # menu-only / empty pages
    docs = [d for d in docs if d.word_count >= MIN_WORDS]
    for d in dropped:
        log.info("dropped (%d words): %s", d.word_count, d.title)

    _save_json(settings.processed_dir / "documents.json", [d.model_dump() for d in docs])
    log.info("Saved %d documents -> %s", len(docs), settings.processed_dir / "documents.json")
    _report(docs)
    return docs


def _report(docs: list[Document]) -> None:
    print("\nWORDS  | TITLE")
    print("-" * 60)
    for d in sorted(docs, key=lambda d: d.word_count):
        print(f"{d.word_count:>6} | {d.title[:45]}")
