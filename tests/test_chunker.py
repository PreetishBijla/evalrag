from evalrag.ingestion.chunker import split_sections


def test_heading_path():
    doc = "# Backup\nIntro\n## pg_dump\n### Options\nA\n## pg_restore\nB"
    assert split_sections(doc) == [
        (["Backup"], "Intro"),
        (["Backup", "pg_dump", "Options"], "A"),
        (["Backup", "pg_restore"], "B"),
    ]


def test_hash_inside_code_is_not_a_heading():
    doc = "# Run\n```bash\n# restart server\npg_ctl restart\n```"
    [(path, text)] = split_sections(doc)
    assert path == ["Run"]
    assert "# restart server" in text


def test_skipped_level_keeps_siblings_apart():
    doc = "# A\n### B\nx\n### C\ny"
    assert [p for p, _ in split_sections(doc)] == [["A", "B"], ["A", "C"]]


def test_text_before_first_heading():
    assert split_sections("hello\n# A\nx")[0] == ([], "hello")
