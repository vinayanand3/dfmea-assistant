# Architecture

## System intent

This project is a hybrid engineering AI system. Deterministic domain rules create the baseline DFMEA and DVP&R structure. Retrieval attaches relevant historical evidence. Optional LLM enrichment can propose additional cited rows, but it is disabled by default and never approves engineering content.

```mermaid
flowchart TD
    A[Engineering files<br/>XLSX, CSV, PDF, DOCX, MD, TXT] --> B[Format-specific parsers]
    B --> C[Engineering-record chunking]
    C --> D[Metadata and content hashing]
    D --> E{Embedding mode}
    E -->|Default| F[all-MiniLM-L6-v2<br/>semantic embeddings]
    E -->|Offline or CI| G[Hashed bag-of-words<br/>lexical fallback]
    F --> H[Local NumPy vector store]
    G --> H
    H --> I[Cosine retrieval]
    I --> J[Document-type filters]
    J --> K[Component-conflict reranker]
    K --> L[Rules-based DFMEA and DVP&R draft]
    K --> M[Optional schema-validated LLM enrichment]
    L --> N[Row-level source attachment]
    M --> N
    N --> O[Requirement, function, risk, and test traceability]
    O --> P[Gap detection]
    P --> Q[Engineer review and approval]
    Q --> R[CSV, XLSX, and Markdown export]
```

## Retrieval path

1. `rag/loader.py` parses each supported format.
2. Spreadsheet rows become one chunk per engineering record. Text documents are divided into bounded, overlapping chunks.
3. Metadata preserves source file, sheet, row, document type, source strength, component, failure mode, and risk category.
4. `rag/embeddings.py` selects MiniLM unless fallback is explicitly forced or the semantic model cannot initialize.
5. `rag/store.py` holds chunk metadata and NumPy vectors, in memory for the app and on disk for the evaluator. Content hashes prevent duplicate chunks.
6. `rag/retriever.py` performs cosine retrieval, metadata filtering, and component-conflict reranking.
7. Generated rows receive source file, sheet, row, chunk ID, evidence preview, confidence, component-match classification, and a change-log event.
8. A retrieval below the configured threshold remains a visibly labeled rules-based fallback.

## Generation path

The application does not ask an LLM to create an entire safety-related analysis from an unconstrained prompt. The baseline generation path uses explicit engineering categories, functions, requirements, failure-mode rules, validation profiles, and AIAG-VDA-aligned Action Priority logic. Historical DFMEA and DVP&R spreadsheet rows in the knowledge base then shape the draft in three ways, recorded in each row's **Draft Basis**:

- **Same part family:** the prior failure, cause, controls, and ratings become the row, replacing the matching generic rule. Prior tests are reused.
- **Different part, same failure:** the rule row stays, with the prior cause and action added for the engineer to check.
- **Different part, shared trait:** a failure the rules do not cover is raised when both parts share a trait such as ultra-high-strength steel or a battery interface.

Prior ratings and criteria are starting points and are worded that way. Rows drafted from a record cite that exact record. Every other row receives retrieved supporting evidence or a visible fallback state.

Optional LLM enrichment operates behind additional controls:

- retrieved context is supplied to the model;
- output must match the application schema;
- citations must reference real retrieved chunk IDs;
- invalid or invented chunk IDs are removed;
- every proposed row requires engineer review.

## Sessions and saved work

The bundled corpus is embedded once per process. Each browser session gets its own in-memory copy, so uploads and clearing affect only that visitor. `logic/saved_work.py` writes the inputs, tables, and knowledge base text to a JSON file that the visitor keeps. Reopening checks the whole file before changing the session and embeds the documents again, so a file also opens where a different embedding model is active.

## Trust boundaries

- Saved work files are untrusted input; a file that fails any check is refused and the current work is kept.
- Uploaded files are treated as engineering reference material, not approval authority.
- Synthetic demo records are labeled as synthetic.
- Numerical targets must be entered from controlled requirements or standards.
- Cross-component sources are labeled as analogies.
- Rules-based fallback rows do not receive artificial retrieval confidence.
- Approval, release, validation, and risk acceptance remain human decisions.

## Deployment

The current deployment is a single-process Streamlit application with an in-memory NumPy vector store per session. This is suitable for a public prototype and small pilot. A production deployment would separate the UI, retrieval service, persistent database, authentication, authorization, secrets, observability, and audit logging.
