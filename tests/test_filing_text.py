"""Unit tests for filing text conversion and passage extraction (synthetic, no network)."""
from acb.ingest.filing_text import html_to_text, passages

HTML = b"""<html><body>
<div style="display:none"><ix:header><ix:hidden>HIDDEN XBRL FACT</ix:hidden></ix:header></div>
<p>Property and Equipment</p>
<p>In fiscal 2023 we changed the estimated useful lives of our servers and network equipment from four to six years.</p>
<table><tr><td>Servers</td><td>$</td><td>1,234</td></tr></table>
<p>Unrelated paragraph one.</p><p>Unrelated two.</p><p>Unrelated three.</p><p>Unrelated four.</p>
<p>We had additional leases, primarily for datacenters, that had not yet commenced of $92.7 billion.</p>
<script>var x = 1;</script>
</body></html>"""


def test_html_to_text_blocks_tables_and_hidden_facts():
    t = html_to_text(HTML)
    lines = t.split("\n")
    assert "Property and Equipment" in lines
    assert any(ln.startswith("Servers") and "1,234" in ln for ln in lines)
    assert "HIDDEN XBRL FACT" not in t and "var x" not in t


def test_passages_find_topics_with_context():
    ps = {topic: txt for topic, _, txt in passages(html_to_text(HTML), context=1)}
    assert "four to six years" in ps["useful_life"]
    assert "Property and Equipment" in ps["useful_life"]  # context line above the hit
    assert "$92.7 billion" in ps["leases_not_commenced"]


def test_overlapping_windows_merge():
    text = "purchase commitments a\nx\npurchase obligations b\ny\nz\nw\nv\nu\npurchase commitments c"
    ps = [p for p in passages(text, context=1) if p[0] == "purchase_commitments"]
    assert [p[1] for p in ps] == [0, 7]
