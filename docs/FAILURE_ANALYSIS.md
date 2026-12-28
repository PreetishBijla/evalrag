# Failure analysis

Measured on 2026-12-28 with `eval/run_retrieval.py`: 15 PostgreSQL 17 documentation
pages and 30 questions (24 answerable, 6 with no answer in the pages).

## Retrieval results

| Method | hit@1 | hit@5 | MRR |
|---|---|---|---|
| Word search | 62% | 83% | 0.72 |
| Meaning search | 88% | 100% | 0.92 |
| Hybrid (RRF) | 75% | 96% | 0.83 |
| Hybrid + reranker | 83% | 100% | 0.89 |

## 1. Hybrid search did not beat meaning search

Merging with word search lowered hit@1 from 88% to 75%. The reranker recovered
part of it (83%). On flag questions, meaning search put a right page first 10 times
out of 10, so word search did not help there either.

Likely cause (not yet tested): RRF weighs both lists equally, so weak word results
push down good meaning results. Word ranking in Postgres also does not give rare
words more weight than common ones.

To try: give the meaning list more weight, then measure on new questions.

## 2. The refusal score cannot separate every question

The threshold was raised from 0.01 to 0.05. On these questions that refuses 5 of
the 6 unanswerable ones (up from 3) and no answerable ones (lowest score: 0.14).

"How do I write a trigger function in PL/pgSQL?" scored 0.79 although the pages do
not answer it. The model's own check refused it when tried through `/ask`.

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
- Most questions were written with the documentation in view.
- One question is about 4 points of hit@1, so small gaps mean little.
- The threshold was chosen and reported on the same questions.
- Answer quality and citation accuracy have not been measured.
- The semantic cache threshold (0.97) has not been tuned.
