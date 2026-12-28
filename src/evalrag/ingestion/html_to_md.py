"""Turn a PostgreSQL documentation page (HTML) into Markdown for the chunker."""
import re
from html.parser import HTMLParser

VOID = {"area", "br", "col", "hr", "img", "input", "link", "meta", "wbr"}
SKIP_TAGS = {"script", "style"}
SKIP_CLASSES = {"navheader", "navfooter", "toc", "id_link", "indexterm"}
NOTES = {"note", "tip", "warning", "caution", "important"}
BLOCKS = {"p", "div", "dl", "dd", "ul", "ol", "table", "blockquote"}


class _Converter(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.blocks: list[str] = []
        self.text = ""  # the block being built
        self.prefix = ""  # "Note: ", waiting for the note's first paragraph
        self.stack: list[tuple[str, str]] = []  # open tags as (tag, role)
        self.row: list[str] = []
        self.first_row = False
        self.glue = False  # keep a list term or bullet with what follows it

    def inside(self, role: str) -> bool:
        return any(r == role for _, r in self.stack)

    def flush(self) -> None:
        if self.inside("cell"):
            self.text += " "
            return
        lines = [" ".join(line.split()) for line in self.text.split("\n")]
        block = "\n".join(line for line in lines if line)
        if not block or block == "-":
            return
        block, self.prefix = self.prefix + block, ""
        if self.glue and self.blocks:
            self.blocks[-1] += "\n" + block
        else:
            self.blocks.append(block)
        self.glue = False
        self.text = ""

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            if tag == "br":
                self.text += "\n"
            return
        attrs = dict(attrs)
        classes = set((attrs.get("class") or "").split())
        role = ""
        if tag in SKIP_TAGS or classes & SKIP_CLASSES:
            role = "skip"
        elif self.inside("skip"):
            pass
        elif tag == "title":
            role = "title"
        elif attrs.get("id") == "docContent":
            role = "content"
        elif not self.inside("content"):
            pass  # site menus must not leave a bullet behind for the first heading
        elif tag == "pre":
            self.flush()
            self.text, role = "", "pre"
        elif re.fullmatch(r"h[1-6]", tag):
            self.flush()
            role = "note-title" if any(t == "div" and r == "note" for t, r in self.stack) else "heading"
        elif tag in ("td", "th"):
            self.text, role = "", "cell"
        elif tag == "tr":
            self.flush()
            self.row = []
        elif tag == "table":
            self.flush()
            self.first_row = True
        elif tag == "dt":
            if not self.glue:
                self.flush()
        elif tag == "li":
            self.flush()
            self.text = "- "
        elif tag in BLOCKS:
            if self.text.strip() != "-":
                self.flush()
            if classes & NOTES:
                role = "note"
        self.stack.append((tag, role))

    def handle_endtag(self, tag):
        if tag in VOID or not any(t == tag for t, _ in self.stack):
            return
        while True:
            open_tag, role = self.stack.pop()
            if open_tag == tag:
                break
        if self.inside("skip") or role in ("skip", "title"):
            return
        if role == "pre":
            code = self.text.strip("\n")
            block = f"```\n{code}\n```"
            if self.glue and self.blocks:
                self.blocks[-1] += "\n" + block
            else:
                self.blocks.append(block)
            self.text, self.glue = "", False
        elif role == "heading":
            title = " ".join(self.text.split())
            self.text = ""
            if title and title != self.title:
                # The page title is the only level 1 heading, so it stays in every path.
                level = max(2, int(tag[1]))
                self.blocks.append(f"{'#' * level} {title}")
        elif role == "note-title":
            self.prefix, self.text = self.text.strip() + ": ", ""
        elif role == "cell":
            self.row.append(" ".join(self.text.split()).replace("|", "\\|"))
            self.text = ""
        elif tag == "tr" and self.row:
            line = "| " + " | ".join(self.row) + " |"
            if self.first_row:
                divider = "|" + "---|" * len(self.row)
                self.blocks.append(f"{line}\n{divider}")
                self.first_row = False
            else:
                self.blocks[-1] += "\n" + line
            self.text = ""
        elif tag == "dt":
            self.flush()
            self.glue = True  # "-a, --data-only" belongs to its description
        elif tag in BLOCKS or tag == "li":
            self.flush()

    def handle_startendtag(self, tag, attrs):
        if tag == "br":
            self.text += "\n"

    def handle_data(self, data):
        if self.inside("skip"):
            return
        if self.inside("title"):
            # The website uses "PostgreSQL: Documentation: 17: pg_dump".
            self.title = " ".join(re.sub(r"^PostgreSQL: Documentation: [\w.]+: ", "", data).split())
            return
        if not self.inside("content"):
            return
        if self.inside("pre"):
            self.text += data
        else:
            # Source line breaks are only spaces; real breaks come from <br>.
            self.text += re.sub(r"\s+", " ", data)


def html_to_markdown(html: str) -> str:
    parser = _Converter()
    parser.feed(html)
    parser.close()
    parser.flush()
    if not parser.blocks:
        raise ValueError("no documentation content found on this page")
    return "\n\n".join([f"# {parser.title}", *parser.blocks])
