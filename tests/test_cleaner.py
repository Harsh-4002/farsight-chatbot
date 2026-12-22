from app.ingestion.cleaner import (
    drop_repeated_lines,
    extract_footer_html,
    extract_main_html,
    html_to_text,
)


def test_headings_become_markdown():
    assert "## Public Finance" in html_to_text("<h2>Public Finance</h2><p>Tax.</p>")


def test_list_items_become_bullets():
    out = html_to_text("<ul><li>Training</li><li>HR</li></ul>")
    assert "- Training" in out and "- HR" in out


def test_inline_tags_stay_on_same_line():
    out = html_to_text("<p>Farsight <strong>Africa</strong> Group</p>")
    assert "Farsight Africa Group" in out


def test_junk_removed_and_entities_decoded():
    out = html_to_text("<script>alert(1)</script><p>Farsight&#8217;s team</p>")
    assert "alert" not in out and "Farsight\u2019s team" in out


def test_empty_input():
    assert html_to_text("") == ""


def test_empty_list_items_dropped():
    out = html_to_text("<ul><li>Nairobi</li><li></li></ul>")
    assert "- Nairobi" in out and "\n-\n" not in out + "\n"


PAGE = """<html><body>
<header><nav><a>Home</a><a>Services</a></nav></header>
<div class="container"><div class="row">
  <div class="col-lg-3 menusect"><ul><li>Service Overview</li></ul></div>
  <div class="col-lg-9 thebody"><h2>Public Sector Advisory</h2><p>We advise governments.</p></div>
</div></div>
<footer><p>info@farsightafrica.com</p></footer>
</body></html>"""


def test_main_html_keeps_content_column_only():
    out = html_to_text(extract_main_html(PAGE))
    assert "## Public Sector Advisory" in out and "We advise governments." in out
    assert "Service Overview" not in out and "Home" not in out and "info@" not in out


def test_main_html_without_content_column_strips_chrome():
    page = ('<body><header>Menu</header><div class="carousel">'
            '<a class="carousel-control"><span class="sr-only">Previous</span></a>'
            '<p>Welcome to Farsight</p></div><footer>Footer</footer></body>')
    out = html_to_text(extract_main_html(page))
    assert out == "Welcome to Farsight"


def test_footer_html():
    assert "info@farsightafrica.com" in html_to_text(extract_footer_html(PAGE))
    assert extract_footer_html("<body><p>x</p></body>") == ""


def test_drop_repeated_lines():
    text = "Tailor Made\n\nAdvisory\n\nTailor Made\n\nAdvisory\n\n## Welcome"
    assert drop_repeated_lines(text) == "Tailor Made\n\nAdvisory\n\n## Welcome"


def test_image_replaced_by_transcription_in_place():
    raw = '<p>Before</p><img src="https://x/overview.png"><p>After</p><img src="https://x/photo.jpg">'
    out = html_to_text(raw, {"https://x/overview.png": "- Public Finance"})
    assert out == "Before\n\n- Public Finance\n\nAfter"


def test_tab_titles_become_headings_on_their_panes():
    raw = """<ul class="nav nav-tabs"><li><a>Introduction</a></li><li><a>Public Finance</a></li></ul>
    <div class="tab-content">
      <div class="tab-pane active"><p>We advise governments.</p></div>
      <div class="tab-pane"><p>Tax automation.</p></div>
    </div>"""
    out = html_to_text(raw)
    assert out == "### Introduction\n\nWe advise governments.\n\n### Public Finance\n\nTax automation."


def test_tabs_paired_by_target_and_hidden_panes_dropped():
    raw = """<ul class="nav-tabs"><li><a data-target="#t2">Board</a></li>
    <!--<li><a data-target="#t1">Old</a></li>--></ul>
    <div class="tab-content">
      <div class="tab-pane" id="t1"><p>Hidden text.</p></div>
      <div class="tab-pane" id="t2"><p>Visible text.</p></div>
    </div>"""
    assert html_to_text(raw) == "### Board\n\nVisible text."
