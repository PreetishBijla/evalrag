import re

HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
FENCE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")


def split_sections(markdown: str) -> list[tuple[list[str], str]]:
    """Return (heading_path, text) for each section that has text."""
    stack: list[tuple[int, str]] = []  # open headings as (level, title)
    body: list[str] = []
    sections: list[tuple[list[str], str]] = []
    fence = ""  # the marker that opened the current code block, if any

    def save() -> None:
        text = "\n".join(body).strip("\n")
        if text.strip():
            sections.append(([title for _, title in stack], text))
        body.clear()

    for line in markdown.splitlines():
        marker = FENCE.match(line)
        if fence:
            # Only a bare marker of the same kind, at least as long, closes it.
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = ""
        elif marker:
            fence = marker[1]
        elif heading := HEADING.match(line):
            save()
            level = len(heading[1])
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, heading[2].strip()))
            continue
        body.append(line)

    save()
    return sections
