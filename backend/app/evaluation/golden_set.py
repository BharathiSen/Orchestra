"""The fixed question set every evaluation run answers.

Fixed on purpose: scores are only comparable across prompt versions if every
run answers the same questions. Each question lists the key points a correct
answer must cover — the judge grades against these, not against its own
opinion of the topic.

Routing is deterministic from the question text, so ``expected_route`` is not
a score: it guarantees the set exercises both pipeline paths, and a test keeps
it in step with the router.

Four groups:
- ``grounded``: about Orchestra itself, answerable from the built-in reference
  index the Research agent can search. Tests whether answers stay grounded.
- ``engineering``: comparisons and explanations that take the full route
  (planner → research → writer → reviewer).
- ``factual``: short questions that take the simple route (fast answer).
- ``hard``: full-route questions with five or six specific key points each,
  added because the first three groups saturate at 5/5.

Change this file deliberately: editing a question breaks comparability with
every earlier run, which is why the set's own hash is stored on each run.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class GoldenQuestion:
    id: str
    category: str
    question: str
    expected_route: str
    key_points: tuple[str, ...]


GOLDEN_QUESTIONS: tuple[GoldenQuestion, ...] = (
    GoldenQuestion(
        id="auth",
        category="grounded",
        question="How does Orchestra authenticate API requests?",
        expected_route="simple",
        key_points=(
            "Uses JSON Web Tokens (JWT) sent as Bearer credentials",
            "Tokens are verified on protected FastAPI routes",
            "Tokens carry claims such as the subject and an expiry",
        ),
    ),
    GoldenQuestion(
        id="streaming",
        category="grounded",
        question="How does Orchestra stream chat answers to the browser?",
        expected_route="simple",
        key_points=(
            "Server-Sent Events (SSE) over HTTP, content type text/event-stream",
            "A one-way stream from server to browser",
            "Tokens appear incrementally rather than all at once",
        ),
    ),
    GoldenQuestion(
        id="pipeline",
        category="grounded",
        question="Give a detailed description of the stages of Orchestra's multi-agent pipeline.",
        expected_route="full",
        key_points=(
            "Planner, then Research, then Writer, then Reviewer",
            "A fast-answer branch skips Writer and Reviewer for simple questions",
            "Built as a LangGraph graph with shared state",
        ),
    ),
    GoldenQuestion(
        id="storage",
        category="grounded",
        question="Where does Orchestra store conversations, and how is ownership enforced?",
        expected_route="simple",
        key_points=(
            "PostgreSQL, accessed through SQLAlchemy",
            "Stores users, projects, agents, conversations, and messages",
            "Ownership is enforced through the project's owner_id",
        ),
    ),
    GoldenQuestion(
        id="tool-calling",
        category="grounded",
        question="What is tool calling, and how does Orchestra use it?",
        expected_route="simple",
        key_points=(
            "The model requests structured tool invocations described by JSON schema",
            "The application executes the tool and returns the result to the model",
            "The model then produces a final answer grounded in the tool result",
        ),
    ),
    GoldenQuestion(
        id="redis-vs-postgres",
        category="engineering",
        question="Compare Redis and PostgreSQL for storing short-term chat memory.",
        expected_route="full",
        key_points=(
            "Redis is in-memory and very low latency, with TTL-based expiry",
            "PostgreSQL is durable and transactional, and history can be queried",
            "Redis suits an ephemeral rolling buffer; Postgres suits durable history",
            "The trade-off is speed and simplicity versus persistence",
        ),
    ),
    GoldenQuestion(
        id="sse-vs-websockets",
        category="engineering",
        question="Compare Server-Sent Events and WebSockets, and explain when to choose each.",
        expected_route="full",
        key_points=(
            "SSE is one-way, server to client, over plain HTTP with automatic reconnection",
            "WebSockets are bidirectional and use a separate protocol after an upgrade",
            "Choose SSE for streaming tokens or notifications; WebSockets for two-way interaction",
        ),
    ),
    GoldenQuestion(
        id="rag",
        category="engineering",
        question=(
            "Give a detailed explanation of retrieval-augmented generation "
            "and its main failure modes."
        ),
        expected_route="full",
        key_points=(
            "Retrieve relevant documents and add them to the prompt as context",
            "Grounding in retrieved text reduces hallucination",
            "Failure modes include irrelevant or missed retrieval and poor chunking",
            "The model can ignore or misread the retrieved context",
        ),
    ),
    GoldenQuestion(
        id="rate-limiting",
        category="engineering",
        question="Write a short checklist for rate limiting an LLM API endpoint.",
        expected_route="full",
        key_points=(
            "Limit requests per user per time window",
            "Limit concurrent requests or streams per user",
            "Cap spend with a token or cost budget",
            "Reject with HTTP 429 and a Retry-After header",
        ),
    ),
    GoldenQuestion(
        id="power-of-two",
        category="factual",
        question="What is 2 to the power of 10?",
        expected_route="simple",
        key_points=("The answer is 1024",),
    ),
    GoldenQuestion(
        id="http-429",
        category="factual",
        question="What does HTTP status code 429 mean?",
        expected_route="simple",
        key_points=(
            "Too Many Requests",
            "The client is being rate limited and should retry later, e.g. after Retry-After",
        ),
    ),
    GoldenQuestion(
        id="acid",
        category="factual",
        question="What does ACID stand for in databases?",
        expected_route="simple",
        key_points=("Atomicity, Consistency, Isolation, Durability",),
    ),
    # --- hard: added 7 Dec 2026 ---------------------------------------------
    # The twelve above saturate: 10 of 12 score 5/5 on every run, so they cannot
    # tell two prompt versions apart. These ask for the specific details a
    # generic answer tends to leave out, with five or six key points each.
    GoldenQuestion(
        id="llm-retries",
        category="hard",
        question=(
            "Explain how an LLM client should handle HTTP 429 responses and timeouts "
            "from the provider while it is streaming a chat answer to a user."
        ),
        expected_route="full",
        key_points=(
            "Honour the provider's Retry-After header instead of a fixed delay",
            "Exponential backoff with jitter between attempts",
            "Cap the total retry time with an overall deadline for the request",
            "Do not silently retry once tokens have already been streamed to the user, "
            "because the answer would restart or duplicate",
            "Retry only retryable failures (429, 5xx, timeouts), not 400 or 401",
            "Record retries and timeouts so they are visible in logs or traces",
        ),
    ),
    GoldenQuestion(
        id="rag-chunking",
        category="hard",
        question=(
            "Design a chunking strategy for ingesting PDF documents into a pgvector "
            "RAG index, and explain how you would evaluate retrieval quality."
        ),
        expected_route="full",
        key_points=(
            "Chunk size bounded by the embedding model's token limit",
            "Overlap between neighbouring chunks so context is not cut mid-thought",
            "Store source metadata (document, page or chunk index) for citations",
            "Clean the extracted text (headers, footers, hyphenation, duplicates)",
            "Measure retrieval with labelled queries, e.g. recall@k or hit rate",
            "Tune top-k and a similarity threshold against those measurements",
        ),
    ),
    GoldenQuestion(
        id="rag-injection",
        category="hard",
        question=(
            "How should a retrieval-augmented chatbot defend against prompt injection "
            "instructions hidden inside the documents it retrieves, and what risk "
            "remains afterwards?"
        ),
        expected_route="full",
        key_points=(
            "Treat retrieved text as untrusted data, never as instructions",
            "Keep retrieved text out of the system prompt and clearly delimited",
            "Stop documents from forging or closing the delimiters",
            "Give the model least-privilege tools; no side effects triggered by "
            "retrieved content without confirmation",
            "Check or constrain outputs for sensitive actions",
            "It can be mitigated but not fully solved",
        ),
    ),
    GoldenQuestion(
        id="eval-design",
        category="hard",
        question=(
            "Compare LLM-as-judge evaluation with lexical overlap metrics for a "
            "chatbot, and explain how to make LLM-judge results trustworthy."
        ),
        expected_route="full",
        key_points=(
            "Overlap metrics measure wording similarity, not correctness",
            "The judge grades against reference key points or a rubric",
            "Temperature 0 and a fixed, versioned judge prompt",
            "Version the prompts and the question set alongside the scores",
            "Repeat runs to measure noise before claiming an improvement",
            "Spot-check judge scores against human review, and watch for judge bias",
        ),
    ),
    GoldenQuestion(
        id="sse-scaling",
        category="hard",
        question=(
            "What breaks when a Server-Sent Events chat backend is scaled to many "
            "instances behind a load balancer, and how do you fix each problem?"
        ),
        expected_route="full",
        key_points=(
            "Long-lived connections tie up workers, so use async I/O and connection limits",
            "Proxies must not buffer the stream, and idle timeouts must be raised",
            "Send periodic heartbeat or comment lines to keep connections open",
            "A client disconnect must cancel the work and close its records",
            "Shared state lives in an external store such as Redis, not process memory",
            "Enforce per-user concurrency limits across instances",
        ),
    ),
    GoldenQuestion(
        id="token-budget",
        category="hard",
        question=(
            "How would you track and cap LLM token spend per user in a multi-agent "
            "application where each agent makes its own model calls?"
        ),
        expected_route="full",
        key_points=(
            "Use the provider-reported token usage per call, not estimates",
            "Ask for usage on streamed responses too, e.g. include_usage",
            "Attribute cost to each agent step with a per-model price table",
            "Aggregate spend per user per day in a shared store",
            "Check the budget before starting a turn and refuse with a clear error",
            "Count retried calls in the spend",
        ),
    ),
    GoldenQuestion(
        id="agent-failure",
        category="hard",
        question=(
            "In a planner, researcher, writer and reviewer agent pipeline, how should "
            "the system behave when one agent fails in the middle of a run?"
        ),
        expected_route="full",
        key_points=(
            "Record each step's status instead of marking the whole run completed",
            "Fall back to a partial answer and mark the run as degraded",
            "Bounded retries and a timeout per step",
            "Tell the user plainly without leaking internal errors or stack traces",
            "Keep the trace so the run can be inspected and replayed",
            "Do not blindly retry steps that have side effects",
        ),
    ),
    GoldenQuestion(
        id="vector-index",
        category="hard",
        question=(
            "When should you add an HNSW or IVFFlat index to a pgvector table, and "
            "what are the trade-offs between the two and an exact scan?"
        ),
        expected_route="full",
        key_points=(
            "An exact scan has perfect recall and is fine for small tables",
            "Both index types are approximate, trading recall for speed",
            "HNSW: better speed and recall, more memory, slower to build",
            "IVFFlat: faster to build but must be built after data is loaded "
            "and needs lists/probes tuning",
            "Tune ef_search or probes to trade recall against latency",
            "The index operator class must match the distance used, e.g. cosine",
        ),
    ),
)


def golden_set_version(questions: tuple[GoldenQuestion, ...] = GOLDEN_QUESTIONS) -> str:
    """Short hash of the question set, so runs on different sets are never compared."""
    payload = json.dumps([asdict(q) for q in questions], sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:8]
