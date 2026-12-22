"""TRANSFORM: HTML -> clean, structure-preserving text (markdown-like)."""
import html
import re
from typing import Optional

from bs4 import BeautifulSoup

JUNK_TAGS = ["script", "style", "noscript", "iframe", "form", "svg", "button"]
BLOCK_TAGS = ["p", "div", "section", "article", "table", "tr", "blockquote", "ul", "ol"]

# Theme-specific (farsightafrica.com) selectors for live-page fallback
MAIN_SELECTOR = ".thebody"                          # content column on inner pages
CHROME_SELECTORS = [                                # repeated on every page -> not content
    "header", "nav", "footer", "script", "style", "noscript",
    ".menusect",                                    # left sub-menu (About/Services links)
    ".carousel-control", ".sr-only",                # slider "Previous"/"Next"
]


def html_to_text(raw_html: str, image_text: Optional[dict[str, str]] = None) -> str:
    """image_text: {img src -> transcription} for infographics whose text is only in pixels."""
    if not raw_html:
        return ""
    soup = BeautifulSoup(raw_html, "html.parser")
    label_tabs(soup)                                # 0. tab titles -> headings on their panes

    for tag in soup(JUNK_TAGS):                     # 1. delete junk completely
        tag.decompose()

    for img in soup.find_all("img"):                # 1b. images -> their transcribed text
        text = (image_text or {}).get(img.get("src", ""))
        if text:
            img.replace_with(f"\n\n{text}\n\n")

    for br in soup.find_all("br"):                  # 2. line breaks
        br.replace_with("\n")

    for level in range(1, 7):                       # 3. headings -> "## Heading"
        for h in soup.find_all(f"h{level}"):
            h.replace_with(f"\n\n{'#' * level} {h.get_text(' ', strip=True)}\n\n")

    for li in soup.find_all("li"):                  # 4. list items -> "- item"
        item = li.get_text(" ", strip=True)
        li.replace_with(f"\n- {item}" if item else "")  # empty items would leave bare "-"

    for block in soup.find_all(BLOCK_TAGS):         # 5. blocks end with blank line
        block.insert_after("\n\n")

    text = html.unescape(soup.get_text())           # 6. &#8217; -> '
    return normalize_whitespace(text)


def label_tabs(soup: BeautifulSoup) -> None:
    """Bootstrap tabs keep titles (ul.nav-tabs) apart from content (.tab-pane).
    Move each title into its pane as an <h3> so the text stays labelled; drop the title list.
    Panes with no visible tab (e.g. a commented-out <li>) are hidden from visitors -> removed."""
    for nav in soup.select(".nav-tabs"):
        content = nav.find_next(class_="tab-content")
        if content is None:
            continue
        panes = content.find_all(class_="tab-pane", recursive=False)
        titled: list = []
        for i, link in enumerate(nav.find_all("a")):
            target = link.get("data-target") or link.get("href") or ""
            if target.startswith("#"):
                pane = content.select_one(target)
            else:
                pane = panes[i] if i < len(panes) else None  # no target -> pair by order
            if pane is None:
                continue
            heading = soup.new_tag("h3")
            heading.string = link.get_text(" ", strip=True)
            pane.insert(0, heading)
            titled.append(pane)
        for pane in panes:
            if not any(pane is t for t in titled):
                pane.decompose()
        nav.decompose()


def extract_main_html(page_html: str) -> str:
    """Full rendered page -> just its own content (no header/menus/footer/slider controls)."""
    soup = BeautifulSoup(page_html, "html.parser")
    main = soup.select_one(MAIN_SELECTOR)           # theme's content column, when present
    if main is None:
        main = soup.body or soup                    # e.g. Home: no content column
    for el in main.select(", ".join(CHROME_SELECTORS)):
        el.decompose()
    return str(main)


def extract_footer_html(page_html: str) -> str:
    """Full rendered page -> site footer only (office addresses, emails, careers)."""
    footer = BeautifulSoup(page_html, "html.parser").find("footer")
    return str(footer) if footer else ""


def drop_repeated_lines(text: str) -> str:
    """Remove lines already seen earlier (sliders/cards render the same text twice)."""
    seen: set[str] = set()
    out: list[str] = []
    for line in text.splitlines():
        if line and line in seen:
            continue
        seen.add(line)
        out.append(line)
    return normalize_whitespace("\n".join(out))


def normalize_whitespace(text: str) -> str:
    text = text.replace("\xa0", " ")                # non-breaking spaces
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in text.splitlines()]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)          # max one blank line
    return text.strip()
