from app.models import Document
from app.processing.chunker import (
    chunk_document,
    dedupe_chunks,
    pack_paragraphs,
    split_sections,
)


def make_doc(text: str, title: str = "Public Sector Advisory") -> Document:
    return Document(id="pages-35", source_type="pages", title=title,
                    url="https://farsightafrica.com/psa/", modified="2024-01-01", text=text)


def test_sections_track_heading_path_and_skip_page_title():
    text = ("## Public Sector Advisory\n\n### Introduction\n\nWe advise.\n\n"
            "### HR Advisory Services\n\nHR text.\n\n#### Recruitment\n\nCandidates.\n\n"
            "### Public Finance\n\nTax.")
    sections = split_sections(text, "Public Sector Advisory")
    assert [(s.path, s.body) for s in sections] == [
        (["Introduction"], "We advise."),
        (["HR Advisory Services"], "HR text."),
        (["HR Advisory Services", "Recruitment"], "Candidates."),
        (["Public Finance"], "Tax."),                # deeper heading closed by shallower one
    ]


def test_heading_only_sections_dropped():
    assert split_sections("#### A\n\n#### B\n\nBody.") == [split_sections("#### B\n\nBody.")[0]]


def test_paragraphs_packed_without_splitting():
    body = "\n\n".join(["a" * 40, "b" * 40, "c" * 40])
    assert pack_paragraphs(body, size=90, overlap=0) == ["a" * 40 + "\n\n" + "b" * 40, "c" * 40]


def test_long_paragraph_split_on_sentences():
    body = "First sentence here. Second sentence here. Third sentence here."
    parts = pack_paragraphs(body, size=45, overlap=0)
    assert parts == ["First sentence here. Second sentence here.", "Third sentence here."]


def test_overlap_repeats_last_sentence():
    body = "One. Two is here.\n\nThree is next."
    first, second = pack_paragraphs(body, size=30, overlap=15)
    assert first == "One. Two is here."
    assert second == "Two is here.\n\nThree is next."


def test_chunk_document_ids_labels_and_min_words():
    text = "## Public Sector Advisory\n\n### Public Finance\n\n" + "Tax automation for revenue authorities. " * 3 + "\n\n### Tiny\n\nToo short."
    chunks = chunk_document(make_doc(text), size=1000, overlap=0, min_words=5)
    assert len(chunks) == 1
    c = chunks[0]
    assert (c.id, c.section, c.url) == ("pages-35#0", "Public Finance", "https://farsightafrica.com/psa/")
    assert c.heading == "Public Sector Advisory — Public Finance"


def test_dedupe_ignores_case_and_spacing():
    a = chunk_document(make_doc("Same   words here in this chunk ok."), min_words=1)
    b = chunk_document(make_doc("same words here in this CHUNK ok."), min_words=1)
    assert len(dedupe_chunks(a + b)) == 1


def test_headings_only_document_kept_as_one_chunk():
    text = "## Case Studies\n\n#### ITAS for Liberia Revenue Authority\n\n#### NDP-9 communication for MOPIED Somalia"
    chunks = chunk_document(make_doc(text, title="Case Studies"), min_words=5)
    assert len(chunks) == 1 and "ITAS for Liberia" in chunks[0].text
