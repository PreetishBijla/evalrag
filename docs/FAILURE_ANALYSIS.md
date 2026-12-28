# Failure analysis

Measured on 2026-12-28 with `eval/run_retrieval.py`: 15 PostgreSQL 17 documentation
pages and 80 questions (70 answerable, 10 with no answer in the pages).

## Retrieval results

| Method | hit@1 | hit@5 | MRR | hit@1, flags (44) | hit@1, everyday wording (26) |
|---|---|---|---|---|---|
| Word search | 64% | 84% | 0.72 | 82% | 35% |
| Meaning search | 86% | 96% | 0.90 | 93% | 73% |
| Hybrid (RRF) | 79% | 91% | 0.84 | 93% | 54% |
| Hybrid + reranker | 77% | 93% | 0.83 | 91% | 54% |

## 1. Hybrid search and reranking did not beat meaning search

Meaning search alone had the best hit@1 and hit@5. The gap is largest for everyday
wording: 73% against 54% for the full pipeline. On flag questions, meaning search and
hybrid tied at 93%.

Likely causes (not yet tested): rank fusion weighs both lists equally, so weak word
results push down good meaning results. The reranker was trained on web search data
and may judge these long documentation chunks poorly.

To try: meaning search alone, a weighted fusion, and reranking meaning results only.
Choose using new questions, not only these.

After reranking, five questions had no expected page in the top 5, for example
"What is restore_command?" and "Will people be locked out of the app while I'm taking
a backup?".

## 2. The rerank score is a weak refusal signal

Some answerable questions score lower than some unanswerable ones, so no threshold
separates them. It was lowered from 0.05, which refused at least 5 answerable
questions, to 0.001. On this run, 0.001 wrongly refuses 2 of 70 and stops 4 of the
10 unanswerable questions before the model call.

The other 6 rely on the model's own check. It has been tried on only one of them
("How do I write a trigger function in PL/pgSQL?", score 0.79), which it refused.

## 3. Long option lists bring in noise

For "how do I leave a table out of a dump?", a chunk listing unrelated `--no-...`
options was reranked above the chunk about `--exclude-table-data`. A likely cause
is that one chunk holds many unrelated options.

## 4. Bugs found along the way

- The HTML converter carried a bullet from the site menu into the first heading,
  which repeated the page title in heading paths. Fixed, with a test.

## Limits of these numbers

- A result counts as correct if it is from a right page, even if that chunk does
  not contain the answer.
- Most questions were written with the documentation in view, mostly by an AI
  assistant, and some were spot-checked by hand.
- One question is about 1.4 points of hit@1 (nearly 4 on everyday wording), so small
  gaps mean little.
- The threshold was chosen and reported on the same questions.
- Answer quality and citation accuracy have not been measured.
- The semantic cache threshold (0.97) has not been tuned.
