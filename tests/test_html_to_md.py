from evalrag.ingestion.chunker import split_sections
from evalrag.ingestion.html_to_md import html_to_markdown

PAGE = """<html><head><title>PostgreSQL: Documentation: 17: pg_dump</title></head><body>
<p>site menu</p>
<div id="docContent">
<div class="navheader"><table><tr><td>Prev</td></tr></table></div>
<h2>pg_dump</h2><p>Exports a
   database.</p>
<h2>Options <a class="id_link" href="#o">#</a></h2>
<dl><dt><code>-a</code><br/><code>--data-only</code></dt><dd><p>Dump only data.</p>
<div class="note"><h3 class="title">Note</h3><p>Be careful.</p></div></dd></dl>
<pre>pg_dump mydb
# a comment</pre>
<table><tr><th>flag</th><th>use</th></tr><tr><td>-a</td><td><p>data</p></td></tr></table>
</div></body></html>"""


def test_structure_survives():
    markdown = html_to_markdown(PAGE)
    assert "-a\n--data-only\nDump only data." in markdown
    assert "Note: Be careful." in markdown
    assert "```\npg_dump mydb\n# a comment\n```" in markdown
    assert "| flag | use |\n|---|---|\n| -a | data |" in markdown
    assert "site menu" not in markdown and "Prev" not in markdown


def test_page_title_stays_in_every_heading_path():
    paths = [path for path, _ in split_sections(html_to_markdown(PAGE))]
    assert paths == [["pg_dump"], ["pg_dump", "Options"]]


def test_site_menu_bullet_does_not_leak_into_first_heading():
    page = PAGE.replace("<p>site menu</p>", "<ul><li>Home</li></ul>")
    assert "- pg_dump" not in html_to_markdown(page)
