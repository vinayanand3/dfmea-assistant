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
5. `rag/store.py` stores JSON metadata and NumPy vectors. Content hashes prevent duplicate chunks.
6. `rag/retriever.py` performs cosine retrieval, metadata filtering, and component-conflict reranking.
7. Generated rows receive source file, sheet, row, chunk ID, evidence preview, confidence, component-match classification, and a change-log event.
8. A retrieval below the configured threshold remains a visibly labeled rules-based fallback.

## Generation path

The application does not ask an LLM to create an entire safety-related analysis from an unconstrained prompt. The baseline generation path uses explicit engineering categories, functions, requirements, failure-mode rules, validation profiles, and AIAG-VDA-aligned Action Priority logic. Retrieval then provides supporting evidence or a visible fallback state.

Deterministic engineering logic is separated from the Streamlit interface:

- `services/risk.py` owns rating, Action Priority, review, and engineering classification rules.
- `services/dfmea.py` owns DFMEA, P-Diagram, FMEA header, and derived-field calculations.
- `services/dvpr.py` owns validation profiles and DVP&R generation.
- `services/traceability.py` owns coverage, traceability, gap, and lessons generation.
- `services/schemas.py` owns shared output schemas and stable labels.
- `app.py` imports and re-exports these functions for backward compatibility while it continues to own UI and workflow orchestration.

## Optional orchestration path

The first agentic learning milestone adds a small LangGraph workflow beside the
existing Streamlit path. It does not replace the application workflow.

```mermaid
flowchart LR
    A[Typed engineering state] --> B[Read-only research node]
    B --> C[Generate drafts node]
    C --> D[Evidence triage specialist]
    D --> E[Validate triage citations]
    E --> F[Bounded risk rationale specialist]
    F --> G[Validate rationale citations]
    G --> H[Coverage analysis node]
    H --> I[Test coverage specialist]
    I --> J[Validate test coverage citation]
    J --> K[Bounded test relevance specialist]
    K --> L[Validate test relevance citation]
    L --> M[Deterministic workflow result]
```

- `orchestration/state.py` defines the typed state shared by graph nodes.
- `orchestration/research.py` injects an existing vector store and wraps the evaluated `retrieve_groups` API without changing its query, filtering, or reranking behavior.
- `research_context` records the component query and the four raw evidence groups in state. It does not modify the knowledge base or generated rows.
- `orchestration/specialist.py` follows a fixed policy: select the first retrieved historical DFMEA failure mode that has a real chunk ID and is not already present in the deterministic draft. It copies at most one source value into a review-only proposal or abstains.
- `orchestration/citations.py` validates that caller-supplied chunk IDs exist in those raw evidence groups. It reports valid, rejected, and uncited candidates without changing either the candidates or evidence.
- `orchestration/rationale.py` accepts an optional injected text generator only after the triage citation is valid. The generator sees a fixed component-field subset and only the cited evidence. It may return one review-only rationale of at most 50 words.
- The rationale node copies source IDs from the validated parent proposal. The generator cannot choose citations. A second named citation gate validates the rationale before the workflow continues.
- `orchestration/test_coverage.py` follows another fixed policy after gap analysis: pair the first open gap with the first eligible ranked historical DVP&R record. It creates one review question or abstains, without claiming the historical test closes the gap.
- A final named citation gate confirms that the test-coverage consideration uses a DVP&R chunk retrieved in the same run.
- `orchestration/test_relevance.py` accepts a separate optional injected text generator only after the test-coverage citation is valid. It receives fixed consideration fields, a fixed component-field subset, and only the exact cited DVP&R evidence.
- The test relevance node may return one review-only explanation of at most 50 words. It copies source IDs from the validated parent, rejects explicit closure and certainty language, and cannot select citations.
- A second test-specific named citation gate validates the relevance explanation before the workflow ends.
- `generate_drafts` calls the existing DFMEA, DVP&R, P-Diagram, and lessons services.
- `analyze_coverage` calls the existing traceability and gap-analysis services.
- `completed_steps` records visible state transitions for tests and later observability.
- `requirements-agentic.txt` keeps LangGraph optional so the baseline app remains usable without agentic mode.

This milestone stops before row grounding, citation attachment, LLM enrichment,
conditional routing, retry logic, autonomous tool selection, persistent
checkpoints, UI integration, or LangSmith tracing. The research results are
visible for a later bounded specialist, and the citation gate defines the
provenance contract the evidence triage specialist must satisfy. The specialist
does not use an LLM, generate or paraphrase engineering content, assign risk,
or apply its proposal to the DFMEA. The gate confirms that a chunk was
retrieved in this run; it does not claim that the chunk semantically proves an
engineering recommendation. Deterministic generation remains baseline-equivalent.

The risk rationale specialist is the first LLM-shaped seam, but no live
provider is required for the default path. With no injected generator, an
invalid parent citation, an exception, empty output, or output above the word
limit, the node abstains and deterministic processing continues. It makes one
call at most, does not retry, and never applies rationale text to DFMEA or
DVP&R artifacts.

The test coverage specialist is deterministic and offline. It does not use an
LLM, perform semantic matching, create a test method, or change DVP&R,
traceability, gap status, or coverage status. Its single consideration remains
separate from every deterministic artifact for engineer review.

The test relevance specialist is another provider-neutral, LLM-shaped seam.
No live provider is configured or required for the default path. With no
injected generator, an
invalid parent citation, missing cited DVP&R evidence, an exception, non-text
or empty output, output above 50 words, or prohibited closure language, the
node abstains. It makes one call at most, does not retry, and never changes
DVP&R, traceability, gaps, or coverage status. Its output remains an
unapproved proposal for engineer review.

Optional Gemini adapters can be installed separately with
`requirements-agentic-gemini.txt`. Test Relevance and Risk Rationale have
independent default-off operator flags:
`AGENTIC_TEST_RELEVANCE_GEMINI_ENABLED` and
`AGENTIC_RISK_RATIONALE_GEMINI_ENABLED`. Enabling one does not enable the
other. A user enters one Gemini API key in a password-masked Streamlit field,
but must accept a separate, capability-specific data-transfer consent and
press a separate button for each call. The key exists only in that Streamlit
session and is never included in files, caches, logs, exports, prompts,
packets, decisions, or generated artifacts.

Each Gemini adapter imports the SDK only when its opted-in request begins. Each
sends one source-bound text request with one candidate, a 96-token output cap,
a 10-second timeout, one total attempt, and no tools, streaming, file uploads,
search grounding, or chat history. The Risk Rationale request contains only
the validated parent proposal ID, failure mode, five allowed component fields,
and the exact parent-cited DFMEA evidence with limited source metadata. Gemini
returns text only. The deterministic node owns the rationale ID and source
chunk IDs, enforces the 50-word limit, and passes those IDs through the final
citation gate. Gemini output is never applied to DFMEA, DVP&R, traceability,
gaps, or exports.

## Session-only human review

The human review loop begins only after the graph finishes and the applicable
citation gates are valid. `orchestration/review.py` creates immutable
composite packets for two proposal types:

- Test Relevance combines the parent test consideration, review-only
  explanation, final citation fields, and exact cited DVP&R evidence.
- Risk Review combines the deterministic Evidence Triage candidate, bounded
  Risk Rationale, both parent and final citation fields, and exact cited DFMEA
  evidence.

The Risk Review builder fails closed unless the rationale points to the exact
triage parent, both validations are `valid`, both validated source-ID lists
match the proposals and one another, neither validation rejects a source, and
every cited DFMEA chunk is still present in the read-only Research results.
A SHA-256 fingerprint binds each packet to its captured proposal, citation,
provider label, model label, and whitelisted evidence snapshot.

The Agent Review tab presents either packet type neutrally and lets an engineer
record one of three session decisions: Accept for follow-up, Reject proposal,
or Defer review. A validated reason code is required, notes are limited to 500
characters, and each packet can receive only one append-only decision event.
Accept means only that further engineering review is warranted. It does not
approve a test, insert a failure mode, change a risk rating or action, close a
gap, or apply content.

Packets and decisions exist only in Streamlit session memory. They are not
written to files, logs, caches, databases, workbook exports, or Markdown
reports. The reviewer display name is self-entered and explicitly
unauthenticated. The UI provides a control that clears the Gemini key, current
proposal, packets, and decision history together.

The graph has no human-interrupt node, checkpoint, resume path, or decision
route. Human governance state remains post-graph and cannot trigger another
agent call or modify DFMEA, DVP&R, traceability, gaps, or exports. This session
ledger is a teaching aid, not a durable enterprise audit record.

When the separate Risk Rationale flag, key, consent, and button are all
present, the application injects one short-lived Gemini generator into one
isolated graph invocation. Any missing gate or provider failure abstains
without a packet. The Risk Review packet is created only after the existing
pre-citation gate, deterministic source-ID assignment, post-citation gate, and
independent two-gate packet validation all succeed.

Optional LLM enrichment operates behind additional controls:

- retrieved context is supplied to the model;
- output must match the application schema;
- citations must reference real retrieved chunk IDs;
- invalid or invented chunk IDs are removed;
- every proposed row requires engineer review.

## Trust boundaries

- Uploaded files are treated as engineering reference material, not approval authority.
- Synthetic demo records are labeled as synthetic.
- Numerical targets must be entered from controlled requirements or standards.
- Cross-component sources are labeled as analogies.
- Rules-based fallback rows do not receive artificial retrieval confidence.
- Approval, release, validation, and risk acceptance remain human decisions.

## Deployment

The current deployment is a single-process Streamlit application with a local JSON and NumPy vector store. This is suitable for a public prototype and small pilot. A production deployment would separate the UI, retrieval service, persistent database, authentication, authorization, secrets, observability, and audit logging.
