# Evaluated RAG Baseline V1

## Purpose

This document freezes the tested non-agentic RAG implementation before LangChain, LangGraph, and LangSmith are introduced.

The current implementation remains the comparison baseline for all future agentic work. Agentic features must be additive and must not silently change retrieval behavior, citation handling, deterministic engineering calculations, traceability, gap detection, or engineer approval requirements.

## Baseline identity

- Baseline date: July 27, 2026
- Branch: `main`
- Commit: `4cfcf73292022b09a5c1e2894f06da79293dd0d1`
- Application: BIW DFMEA and DVP&R AI Assistant
- Workflow type: evaluated RAG with deterministic engineering generation and optional schema-validated LLM enrichment
- Local Python version: `3.14.3`
- Public deployment: Hugging Face Spaces

## Current architecture

1. `rag/loader.py` parses XLSX, CSV, PDF, DOCX, Markdown, and text documents.
2. Spreadsheet rows become engineering-record chunks with file, sheet, row, document type, component, risk, requirement, failure-mode, and test metadata.
3. `rag/embeddings.py` provides MiniLM semantic embeddings and a deterministic hashed bag-of-words fallback.
4. `rag/store.py` persists JSON metadata and NumPy vectors and performs cosine search.
5. `rag/retriever.py` applies document-type filters, similarity thresholds, and component-conflict reranking.
6. Deterministic domain functions generate P-Diagram, DFMEA, DVP&R, traceability, gaps, lessons, and exports.
7. Retrieved evidence is attached at row level with source file, sheet, row, chunk ID, preview, component match, and confidence.
8. Optional LLM suggestions are schema validated and may cite only real retrieved chunk IDs.
9. Engineer review remains mandatory before approval, validation, release, or risk acceptance.

## Test baseline

Command:

```bash
.venv/bin/python -m pytest tests -q
```

Result:

```text
22 passed in 1.38s
```

The suite covers loading, metadata, duplicate handling, replacement, embedding rebuilds, retrieval filtering, component-conflict reranking, distractor handling, prompt construction, LLM schema validation, citation-ID validation, deterministic generation, grounding, traceability, gap analysis, exports, and benchmark quality gates.

## Retrieval benchmark

Benchmark:

- Name: Synthetic BIW RAG retrieval benchmark
- Version: `1.0.0`
- Questions: 30
- Source documents: 6
- Corpus chunks: 13
- Expected-source, expected-marker, and forbidden-distractor checks are defined for every question.

### MiniLM semantic

Embedding model: `sentence-transformers/all-MiniLM-L6-v2`

| Metric | Result |
|---|---:|
| Recall@1 | 93.33% |
| Recall@3 | 100% |
| Recall@5 | 100% |
| MRR | 0.9667 |
| Exact citation@1 | 93.33% |
| Distractor rejection@5 | 100% |
| Average query latency | 14.700 ms |
| P95 query latency | 21.733 ms |
| Indexing time | 1375.001 ms |

### Hashed bag-of-words fallback

Embedding model: `hashed-bow-fallback`

| Metric | Result |
|---|---:|
| Recall@1 | 96.67% |
| Recall@3 | 100% |
| Recall@5 | 100% |
| MRR | 0.9833 |
| Exact citation@1 | 86.67% |
| Distractor rejection@5 | 100% |
| Average query latency | 0.075 ms |
| P95 query latency | 0.091 ms |
| Indexing time | 16.402 ms |

Latency results are local-machine measurements and are not service-level objectives.

## Local dependency snapshot

The baseline virtual environment used:

```text
Python 3.14.3
streamlit 1.58.0
pandas 3.0.3
openpyxl 3.1.5
numpy 2.5.0
sentence-transformers 5.6.0
```

`pip check` reported no broken installed requirements. Deployment dependencies continue to be defined by `requirements.txt`.

## Protected baseline components

The first agentic milestones must reuse or wrap these components:

- `rag/loader.py`
- `rag/embeddings.py`
- `rag/store.py`
- `rag/retriever.py`
- `rag/prompt_builder.py`
- `rag/llm.py`
- `evaluation/benchmark.json`
- `evaluation/run_benchmark.py`
- Existing deterministic engineering generation and validation functions
- Existing test suite and CI retrieval quality gates

Generic LangChain loaders, splitters, retrievers, or vector stores must not replace these components unless a separate benchmark proves equal or better behavior while preserving engineering metadata and citations.

## Regression gates for agentic development

Every agentic pull request must satisfy:

1. All existing tests pass.
2. Recall@3 remains 100% in both embedding modes.
3. Recall@5 remains 100% in both embedding modes.
4. Distractor rejection@5 remains 100%.
5. Cited chunk IDs resolve to real stored chunks.
6. Deterministic RPN and Action Priority results do not change without an explicitly reviewed requirement.
7. Stable requirement, function, failure-mode, action, and test IDs remain unique and linked.
8. Rules-based fallback rows remain visibly labeled.
9. Export cannot imply engineering approval.
10. The application remains usable with agentic mode and LangSmith disabled.

## Reproduction commands

Run tests:

```bash
.venv/bin/python -m pytest tests -q
```

Run fallback retrieval:

```bash
.venv/bin/python -m evaluation.run_benchmark \
  --mode fallback \
  --output-dir /tmp/dfmea-baseline-fallback
```

Run semantic retrieval:

```bash
.venv/bin/python -m evaluation.run_benchmark \
  --mode semantic \
  --output-dir /tmp/dfmea-baseline-semantic
```

Temporary output directories are used so baseline verification does not modify the checked-in evaluation artifacts.

## Next implementation boundary

The next step is to extract reusable deterministic domain functions from `app.py` into service modules without changing their behavior. LangChain tools and LangGraph nodes will call those services and the existing RAG implementation through explicit adapters.

The first agentic milestone will contain only:

1. A typed LangGraph workflow state.
2. A Research Agent using tools that wrap the existing retriever.
3. A bounded DFMEA Specialist using structured output.
4. Deterministic citation and schema validation.
5. A comparison against this baseline.

