# EvalRAG design notes

Short records of the main choices: what was chosen, what else was possible, and what it costs.

## 1. Storage: one Postgres for everything

**Decision.** Chunks, vectors, the full-text index, the answer cache and query logs all live in PostgreSQL with pgvector.

**Alternatives.** A separate vector database, a search engine and a cache such as Redis.

**Why.** There is one service to run, and nothing to keep in sync between stores.

**Cost.** Search, caching and logging share the same resources.

## 2. Chunking: follow the document's structure

**Decision.** Split by headings, then pack paragraphs, code blocks and tables into chunks of up to 450 tokens, counted with the embedding model's tokenizer. The heading path is put in front of each chunk. Prose overlaps by up to 50 tokens.

**Alternatives.** Cut every N characters or words.

**Why.** A chunk keeps its topic, and code and table rows are split only when a single block is too big.

**Cost.** Chunk sizes vary, and a long list of unrelated options can end up in one chunk.

## 3. Re-ingestion: content hashes

**Decision.** Each chunk is identified by a hash of its text. New chunks are embedded, unchanged ones kept and missing ones deleted, in one transaction under a per-document advisory lock. The model runs before the transaction, so no lock is held during embedding.

**Alternatives.** Delete the document's chunks and insert them all again.

**Why.** Loading the same page twice changes nothing and costs no model time.

**Cost.** The hash covers only the text, so changing the embedding model means clearing the table.

## 4. Indexes: HNSW and GIN

**Decision.** HNSW with cosine distance for embeddings, and GIN on a column that combines the `english` and `simple` text search configurations.

**Alternatives.** IVFFlat for vectors, or `english` alone for words.

**Why.** `english` matches word variations and `simple` keeps exact words.

**Cost.** A larger text index. HNSW is approximate, and at this size Postgres may scan the table anyway; its speed benefit has not been measured.

## 5. Hybrid search: fuse ranks, not scores

**Decision.** Take 20 results from meaning search and 20 from word search and merge them with Reciprocal Rank Fusion (k = 60).

**Alternatives.** A weighted sum of normalised scores, or meaning search alone.

**Why.** Cosine distance and text rank are on different scales, while positions can be compared.

**Cost.** Both lists get equal weight and the strength of a match is ignored. On the evaluation set this did worse than meaning search alone.

## 6. Reranking: a cross-encoder on 20 candidates

**Decision.** `ms-marco-MiniLM-L6-v2` scores each candidate together with the question, and the best 5 are kept.

**Alternatives.** No reranker, or a larger model.

**Why.** It is small enough for a CPU and reads the question and chunk together.

**Cost.** It was the slowest stage in single-request timings (2.2 s of 3.8 s), question and chunk share 512 tokens, and it did not improve on meaning search in the evaluation.

## 7. Refusal: two checks

**Decision.** If the best rerank score is below 0.001 the model is not called. Otherwise the model is told to reply that the answer is not in the sources when that is so.

**Alternatives.** One check only.

**Why.** Clearly unrelated questions cost nothing, and the model catches some that score higher.

**Cost.** No threshold separates answerable from unanswerable questions: on the evaluation set 0.001 wrongly refused 2 of 70. The threshold was chosen on the same questions.

## 8. Generation: plain HTTP and checked citations

**Decision.** Call Gemini over HTTP, retrying rate limits and server errors up to 3 attempts. Sources are numbered, and citation numbers that match no source are removed.

**Alternatives.** The official SDK, or a framework.

**Why.** Every part of the request is visible.

**Cost.** Retries and response parsing are maintained by hand. A valid citation number does not prove the source supports the sentence.

## 9. Semantic cache: similar and compatible

**Decision.** Reuse an answer when the question embeddings are at least 0.97 similar and both questions share the same flags, numbers and words such as include or exclude. Entries expire after 24 hours and are ignored after documents, models or the prompt change.

**Alternatives.** Exact text matching, or similarity alone.

**Why.** Questions with opposite meanings can have very similar embeddings.

**Cost.** The word list can miss opposites, and 0.97 has not been tuned.

## 10. Async: keep model work off the event loop

**Decision.** Embedding, reranking and the Gemini call run in threads, and no database connection is held while they run.

**Alternatives.** Call them directly in the request handler, or run model workers as a separate service.

**Why.** The server can keep accepting requests while a model is busy, without extra services.

**Cost.** Threads still compete for the same CPU, and throughput under load has not been measured.

## 11. Evaluation: a fixed corpus and a CI gate

**Decision.** 80 questions (70 answerable) over 15 pages kept in the repository. CI compares hit@1, hit@5 and MRR with a saved baseline and fails on a drop of more than 0.03.

**Alternatives.** Download the pages on each run, or check scores by hand.

**Why.** A change to the website cannot change the result, and a quality drop is visible before merging.

**Cost.** A small set, mostly written by an AI assistant; a right page counts even if the chunk lacks the answer. The gate takes a few minutes.
