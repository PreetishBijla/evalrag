"""Pack one section's text into chunks of at most max_tokens."""
import re
from collections.abc import Callable

Counter = Callable[[str], int]
FENCE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")


def split_blocks(text: str) -> list[str]:
    """Split on blank lines, keeping each code block whole."""
    blocks: list[str] = []
    current: list[str] = []
    fence = ""

    def save() -> None:
        if current:
            blocks.append("\n".join(current))
            current.clear()

    for line in text.splitlines():
        marker = FENCE.match(line)
        if fence:
            current.append(line)
            if marker and marker[1].startswith(fence) and not marker[2].strip():
                fence = ""
                save()
        elif marker:
            save()
            fence = marker[1]
            current.append(line)
        elif line.strip():
            current.append(line)
        else:
            save()
    save()
    return blocks


def _group(parts: list[str], sep: str, count: Counter, limit: int) -> list[str]:
    """Join neighbouring parts while they stay within the limit."""
    groups: list[str] = []
    for part in parts:
        if groups and count(groups[-1] + sep + part) <= limit:
            groups[-1] += sep + part
        else:
            groups.append(part)
    return groups


def split_big_block(block: str, count: Counter, limit: int) -> list[str]:
    """Split an oversized block between lines, or between words if a line is too long."""
    lines = block.split("\n")
    head: list[str] = []  # repeated at the start of every piece
    tail: list[str] = []  # repeated at the end of every piece
    if marker := FENCE.match(lines[0]):
        head, body = [lines[0]], lines[1:]
        tail = [marker[1]]
        if body and body[-1].strip().startswith(marker[1]):
            body = body[:-1]
    elif len(lines) > 2 and lines[0].lstrip().startswith("|") and set(lines[1].strip()) <= set("|-: "):
        head, body = lines[:2], lines[2:]  # table header and divider
    else:
        body = lines

    room = max(1, limit - count("\n".join(head + tail)))
    parts: list[str] = []
    for line in body:
        if count(line) <= room:
            parts.append(line)
        else:  # a single word longer than the limit stays whole
            parts.extend(_group(line.split(), " ", count, room))
    return ["\n".join(head + [piece] + tail) for piece in _group(parts, "\n", count, room)]


def overlap_text(block: str, count: Counter, limit: int) -> str:
    """Last words of a prose block. Code and tables are never cut for overlap."""
    if FENCE.match(block.split("\n", 1)[0]) or block.lstrip().startswith("|"):
        return ""
    words = block.split()
    start = len(words)
    while start > 0 and count(" ".join(words[start - 1 :])) <= limit:
        start -= 1
    return " ".join(words[start:])


def pack_section(text: str, count: Counter, max_tokens: int = 450, overlap: int = 50) -> list[str]:
    blocks: list[str] = []
    for block in split_blocks(text):
        if count(block) <= max_tokens:
            blocks.append(block)
        else:
            blocks.extend(split_big_block(block, count, max_tokens))

    chunks: list[str] = []
    current: list[str] = []
    for block in blocks:
        if current and count("\n\n".join([*current, block])) > max_tokens:
            chunks.append("\n\n".join(current))
            carry = overlap_text(current[-1], count, overlap)
            fits = carry and count(f"{carry}\n\n{block}") <= max_tokens
            current = [carry] if fits else []
        current.append(block)
    if current:
        chunks.append("\n\n".join(current))
    return chunks
