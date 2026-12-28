from evalrag.ingestion.packer import pack_section, split_blocks


def words(text: str) -> int:
    """Stand-in token counter, so tests need no model download."""
    return len(text.split())


def para(prefix: str, n: int) -> str:
    return " ".join(f"{prefix}{i}" for i in range(n))


def test_code_block_stays_whole():
    text = "intro\n```sql\nSELECT 1;\n\nSELECT 2;\n```\noutro"
    assert split_blocks(text) == ["intro", "```sql\nSELECT 1;\n\nSELECT 2;\n```", "outro"]


def test_packs_until_full_with_overlap():
    text = "\n\n".join([para("a", 4), para("b", 4), para("c", 4)])
    chunks = pack_section(text, words, max_tokens=10, overlap=2)
    assert len(chunks) == 2
    assert chunks[1].startswith("b2 b3\n\nc0")


def test_no_chunk_exceeds_limit():
    code = "```\n" + "\n".join(para("x", 3) for _ in range(20)) + "\n```"
    text = para("a", 35) + "\n\n" + code
    chunks = pack_section(text, words, max_tokens=12, overlap=3)
    assert chunks and all(words(c) <= 12 for c in chunks)
    assert all(c.count("```") % 2 == 0 for c in chunks)


def test_big_table_repeats_header():
    table = "| flag | use |\n|---|---|\n" + "\n".join(f"| f{i} | u{i} |" for i in range(10))
    chunks = pack_section(table, words, max_tokens=20, overlap=3)
    assert len(chunks) > 1
    assert all(c.startswith("| flag | use |") for c in chunks)


def test_empty_text():
    assert pack_section("", words) == []
