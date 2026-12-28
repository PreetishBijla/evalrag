import asyncio

from evalrag.generation.answer import REFUSAL, answer_question
from evalrag.generation.gemini import Generation, parse


def chunk(score: float) -> dict:
    return {"content": "text", "source_path": "a.md", "heading_path": ["A"], "rerank_score": score}


def ask(score: float, reply: str) -> tuple[dict, list]:
    calls = []

    async def search(question):
        return [chunk(score)]

    def fake_generate(system, prompt):
        calls.append(prompt)
        return Generation(reply, 10, 5)

    return asyncio.run(answer_question("q?", search, fake_generate, min_score=0.5)), calls


def test_low_score_refuses_without_calling_the_model():
    result, calls = ask(0.1, "unused")
    assert result["refused"] and result["answer"] == REFUSAL
    assert calls == []


def test_answer_keeps_only_real_citations():
    result, _ = ask(0.9, "Use -T [1], not [7].")
    assert not result["refused"]
    assert [s["number"] for s in result["sources"]] == [1]


def test_model_can_refuse_too():
    result, _ = ask(0.9, "NOT_IN_DOCS")
    assert result["refused"] and result["sources"] == []
    assert result["prompt_tokens"] == 10  # the call still cost something


def test_parse_skips_thoughts_and_counts_their_tokens():
    reply = parse(
        {
            "candidates": [{"content": {"parts": [{"text": "hm", "thought": True}, {"text": "Hi"}]}}],
            "usageMetadata": {"promptTokenCount": 3, "candidatesTokenCount": 1, "thoughtsTokenCount": 2},
        }
    )
    assert (reply.text, reply.prompt_tokens, reply.completion_tokens) == ("Hi", 3, 3)


def test_invented_citations_are_removed_from_the_text():
    result, _ = ask(0.9, "Use -T [1, 7], not -t [9]. In SQL, tags[2] and `x [3]` stay.")
    assert result["answer"] == "Use -T [1], not -t. In SQL, tags[2] and `x [3]` stay."
    assert [s["number"] for s in result["sources"]] == [1]
