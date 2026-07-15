# Policy-Verified Chatbot Auditor

A formal-verification-backed audit engine for customer service chatbots. Extracts rules from policy documents, translates them to Z3 constraints, finds violations via SMT solving, and powers a live chat with verified/standard/handoff response lanes.

## Architecture

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  policy.md  │     │ bot_logic   │     │   LLM       │
│  (human)    │     │ (chatbot)   │     │ (Groq/      │
│             │     │             │     │  Ollama)    │
└──────┬──────┘     └──────┬──────┘     └──────┬──────┘
       │                   │                   │
       ▼                   ▼                   │
  ┌─────────┐        ┌─────────┐              │
  │ Stage 1 │        │ Stage 1 │   Ingest     │
  │ Ingest  │        │ Ingest  │              │
  └────┬────┘        └────┬────┘              │
       │                   │                   │
       ▼                   ▼                   │
  ┌─────────┐        ┌─────────┐              │
  │ Stage 2 │◄───────│ Stage 2 │   Extract ◄──┘
  │ Extract │  LLM   │ Extract │   Rules
  └────┬────┘        └────┬────┘
       │                   │
       ▼                   ▼
  ┌─────────┐        ┌─────────┐
  │ Stage 3 │        │ Stage 3 │   Translate → Z3
  └────┬────┘        └────┬────┘
       │                   │
       └────────┬──────────┘
                ▼
          ┌──────────┐
          │ Stage 4  │   Match + Z3 Solve
          │ (Z3 SAT) │
          └────┬─────┘
               │
               ▼
          ┌──────────┐
          │ Stage 5  │   Classify severity
          └────┬─────┘
               │
               ▼
          ┌──────────┐
          │ Stage 6  │   Render report (MD/HTML)
          └──────────┘
```

### Live Chat Pipeline (Stages 7–11)

```
User Message → Stage 7 (Extract Facts)
             → Stage 8 (Completeness Check)
             → Stage 9 (Route to Lane)
             → Stage 10 (Execute Lane)
             → Stage 11 (Generate Response)
```

## Quick Start

### 1. Install Dependencies

```bash
cd policy-auditor
pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env with your GROQ_API_KEY or OLLAMA_HOST
```

### 3. Run Audit (CLI)

```bash
python -m src.cli.run_audit --company meridian_goods
python -m src.cli.run_audit --company northwind_travel --format html
```

### 4. Run API Server

```bash
uvicorn src.api.main:app --reload --port 8000
```

### 5. Run Frontend

```bash
cd frontend
npm install
npm run dev
```

### 6. Run Tests

```bash
pytest tests/ -v
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/audit/run` | Run full audit pipeline |
| `GET` | `/audit/report/{id}` | Get rendered audit report |
| `POST` | `/chat/message` | Send message in live chat |
| `GET` | `/chat/history/{id}` | Get chat session history |
| `GET` | `/health` | Provider health check |

## Project Structure

- **`config/`** — YAML settings for LLM providers and lane routing
- **`data/`** — Per-company policy documents and bot logic
- **`cache/`** — Content-addressed LLM response cache
- **`src/core/`** — Shared types (Rule, Fact, Finding) and variable registry
- **`src/llm/`** — Provider-agnostic LLM client with Groq + Ollama adapters
- **`src/audit/`** — Stages 1–6: ingest → extract → Z3 → solve → classify → report
- **`src/live/`** — Stages 7–11: facts → completeness → route → lanes → phrasing
- **`src/api/`** — FastAPI REST endpoints
- **`src/cli/`** — Command-line interface
- **`frontend/`** — React + Vite dashboard and live chat UI
- **`tests/`** — pytest test suite with fixtures

## Demo Companies

1. **Meridian Goods** — E-commerce customer service (returns, discounts, shipping)
2. **Northwind Travel** — Travel booking service (cancellations, rebooking, luggage)

## License

MIT


# Policy-Verified Chatbot Auditor — Architecture & Design Doc

This is the design doc to review *before* code. It covers: repo layout, what
every file/module is responsible for, how the LLM provider layer works (Groq
+ Ollama, no vendor lock-in), and what the frontend actually looks like
screen-by-screen. Code comes after this is signed off.

One correction to the original spec worth flagging up front: the original
spec said "no provider-abstraction layer — not worth the time this week."
Since you now want swappable free/local providers (Groq, Ollama), that
decision is reversed — we *do* need a thin provider abstraction. It's kept
deliberately small (one interface, two adapters) so it doesn't become a
project of its own.

---

## 1. Design goals this doc has to satisfy

1. **Genericity is structural, not promised.** No file under `src/` may
   contain a domain noun ("refund," "shipping," "subscription," "SLA").
   Anything company-specific lives under `data/<company>/` as plain files —
   swapping companies means pointing at a different folder, zero diffs in
   `src/`.
2. **LLM calls are provider-agnostic and free-tier friendly.** Groq
   (fast, generous free tier, OpenAI-compatible API) as the default hosted
   option, Ollama (fully local, zero cost, zero API key) as the offline
   fallback. Both implement the same interface so switching is a config
   change, not a code change.
3. **The solver, not the LLM, owns the verdict.** Z3 is the only thing
   that produces `Match` / `Contradiction` / `Stale` / `Orphaned`. This is
   non-negotiable and is enforced by keeping Z3 logic in a module the LLM
   layer never imports from, and vice versa.
4. **Two runnable surfaces**: an audit CLI/report generator, and a live
   chat web app. They share the rule-extraction and translation code but
   are otherwise independent processes.
5. **POC-grade, not toy-grade.** That means: real error handling for LLM
   parse failures, a real (if small) test fixture set, config files instead
   of hardcoded paths, and a demo script that proves genericity by running
   two different company datasets through identical code.

---

## 2. Repository layout

```
policy-auditor/
├── config/
│   ├── settings.yaml            # active provider, model names, temperature defaults
│   └── lanes.yaml                # per-company lane/escalation config (Stage 9)
│
├── data/
│   ├── meridian_goods/           # demo company #1
│   │   ├── policy.md
│   │   └── bot_logic.txt
│   └── northwind_travel/         # demo company #2 — proves genericity
│       ├── policy.md
│       └── bot_logic.txt
│
├── cache/                        # content-addressed LLM response cache (offline-safe)
│
├── src/
│   ├── llm/
│   │   ├── base.py               # LLMProvider abstract interface
│   │   ├── groq_provider.py       # Groq adapter (OpenAI-compatible SDK)
│   │   ├── ollama_provider.py     # Ollama adapter (local HTTP API)
│   │   ├── client.py              # provider-agnostic call_llm() + caching
│   │   └── prompts/
│   │       ├── extract_rules.txt      # Stage 2 prompt template
│   │       ├── translate_z3.txt       # Stage 3 prompt template
│   │       ├── extract_facts.txt      # Stage 7 prompt template
│   │       ├── clarify_question.txt   # Stage 8 phrasing prompt
│   │       └── constrained_phrasing.txt  # Stage 11 prompt template
│   │
│   ├── audit/
│   │   ├── ingest.py               # Stage 1
│   │   ├── extract_rules.py        # Stage 2
│   │   ├── translate_z3.py         # Stage 3
│   │   ├── solve.py                # Stage 4
│   │   ├── classify.py             # Stage 5 (deterministic, no LLM import)
│   │   └── report.py               # Stage 6 (markdown/HTML renderer)
│   │
│   ├── live/
│   │   ├── extract_facts.py        # Stage 7
│   │   ├── completeness.py         # Stage 8
│   │   ├── router.py               # Stage 9 (hardcoded structural logic only)
│   │   ├── lanes.py                # Stage 10 (verified / standard / handoff)
│   │   └── phrasing.py             # Stage 11
│   │
│   ├── core/
│   │   ├── schema.py              # Rule, Fact, Finding, Chunk dataclasses — shared types
│   │   ├── rule_matching.py       # Stage 4 input: pairs policy rules to bot rules
│   │   └── variables.py           # variable-type registry (Int/Bool/Real/enum-as-Int)
│   │
│   ├── api/
│   │   ├── main.py                # FastAPI app, mounts routers below
│   │   ├── audit_routes.py        # POST /audit/run, GET /audit/report/{id}
│   │   ├── chat_routes.py         # POST /chat/message, GET /chat/history/{id}
│   │   └── models.py              # pydantic request/response models
│   │
│   └── cli/
│       └── run_audit.py           # `python -m src.cli.run_audit --company meridian_goods`
│
├── frontend/                      # see Section 4 — separate Vite/React app
│   ├── src/
│   │   ├── pages/
│   │   │   ├── AuditDashboard.tsx
│   │   │   └── LiveChat.tsx
│   │   ├── components/
│   │   │   ├── FindingCard.tsx
│   │   │   ├── CounterexampleTable.tsx
│   │   │   ├── ChatBubble.tsx
│   │   │   ├── TrustBadge.tsx
│   │   │   └── LaneIndicator.tsx
│   │   └── api.ts                 # fetch wrappers to FastAPI backend
│   └── package.json
│
├── tests/
│   ├── test_translate_z3.py       # Day-1 validation rules live here first
│   ├── test_solve.py
│   ├── test_ingest.py
│   └── fixtures/
│       └── hand_written_rules.json   # the 2–3 rules used to de-risk Stage 3 on Day 1
│
├── .env.example                   # GROQ_API_KEY=, OLLAMA_HOST=, LLM_PROVIDER=
└── README.md
```

Why this split: `src/audit/` and `src/live/` never import from each other
except through `src/core/` shared types — that boundary is what keeps
Stage 4's solver-owned verdict from leaking implicit trust into the live
path, and keeps the two pipelines independently testable.

---

## 3. Module responsibilities (what goes in each file)

### `src/llm/base.py`
Defines the one interface everything else depends on:
```python
class LLMProvider(ABC):
    def complete(self, system: str, user: str, temperature: float, max_tokens: int) -> str: ...
```
Nothing outside `src/llm/` ever imports `groq` or `ollama` directly — every
other module calls `src.llm.client.call_llm(...)`, which resolves to
whichever provider `config/settings.yaml` names.

### `src/llm/groq_provider.py`
Wraps Groq's OpenAI-compatible chat completions endpoint. Groq is the
default because it's free-tier, fast (LPU inference), and has strong
open models (Llama 3.3 70B, etc.) that are good enough for structured
extraction tasks. Handles Groq-specific rate-limit errors (429) with a
short backoff-retry, since free tiers throttle.

### `src/llm/ollama_provider.py`
Talks to a local Ollama server (`http://localhost:11434` by default).
Zero API key, zero network dependency, fully offline — this is the
fallback for demo environments with no internet, and for anyone who wants
zero marginal cost per call. Slower and weaker than Groq's hosted models
depending on what's pulled locally, so it's the fallback, not the default.

### `src/llm/client.py`
- Reads `LLM_PROVIDER` from env/config (`groq` | `ollama`).
- Instantiates the right adapter once per process.
- Wraps every `.complete()` call in the same content-addressed disk cache
  described in the original spec (hash of system+user+model+temperature →
  `cache/<hash>.json`). This means: same rule text in → same cached
  translation out, deterministic demo replay, and a real reviewable
  artifact per the "one reviewable translation" claim.
- On cache miss with no reachable provider (no Groq key, no Ollama
  running): raises a clear error, never fabricates a response. This is the
  same "never silently guess" principle as `translation_failed` routing.

### `src/llm/prompts/*.txt`
Every prompt template lives here as a plain text file, not an inline
string in Python. This is a genericity enforcement mechanism as much as a
convenience: code review of `src/` for domain nouns only needs to check
these five files, and CI can grep them for a denylist of words like
"refund"/"shipping" to catch accidental hardcoding before it ships.

### `src/audit/ingest.py` (Stage 1)
Unstructured-text chunker. Splits on heading-like lines or paragraph
breaks. No file-format assumptions — same function handles a markdown
policy doc and a plain-text rule list.

### `src/audit/extract_rules.py` (Stage 2)
Calls `translate_z3`'s sibling prompt (`extract_rules.txt`) at low
temperature. Returns `Rule` objects tagged `source: policy` or
`source: bot`. Contains zero domain vocabulary — the prompt says "extract
atomic, checkable rules," full stop.

### `src/audit/translate_z3.py` (Stage 3 — the risky stage)
Converts each `Rule.condition`/`Rule.action` string into a Z3
`BoolRef` via an intermediate typed DSL (a small JSON schema for
comparisons/booleans/enums-as-ints) that this module compiles into
`z3-solver` calls. Anything that doesn't parse cleanly gets
`status: translation_failed` and is written to a human-review queue file
(`data/<company>/review_queue.json`) — never dropped, never guessed.

### `src/audit/solve.py` (Stage 4)
Takes matched policy/bot rule pairs from `core/rule_matching.py`, asks Z3
whether `policy_condition AND NOT bot_condition` (and the reverse) is
satisfiable. Returns a `Finding` with a concrete counterexample when Z3
finds one. No LLM import in this file, ever.

### `src/audit/classify.py` (Stage 5)
Pure deterministic Python: severity ordering
(`Contradiction > Stale > Orphaned > Match`), dedup, sort. No LLM import —
this is the trust boundary the spec calls out, and it's enforced the same
way as Stage 4: the import statement itself is the guarantee.

### `src/audit/report.py` (Stage 6)
Renders sorted findings to markdown (default) or HTML. Each finding block
shows: policy rule text, bot rule text, classification, counterexample
values (if any). Callable standalone from the CLI even before the live
app exists.

### `src/live/extract_facts.py` (Stage 7)
Same variable schema as Stage 3. Flags missing required facts rather than
defaulting them.

### `src/live/completeness.py` (Stage 8)
Diffs required variables (from the matched verified rule) against
extracted variables. No LLM needed for the diff itself; only the
clarifying-question phrasing calls the LLM (`clarify_question.txt`).

### `src/live/router.py` (Stage 9)
Hardcoded *structural* logic only: does a verified rule exist for this
topic with all facts present → verified lane; does the topic have policy
text but no verified rule → standard lane; contradictory/ambiguous/missing
facts the customer won't give → handoff. Per-company escalation
tweaks come from `config/lanes.yaml`, never from editing this file.

### `src/live/lanes.py` (Stage 10)
Three functions, one per lane, each independently testable:
`run_verified_lane`, `run_standard_lane`, `run_handoff_lane`.

### `src/live/phrasing.py` (Stage 11)
Verified-lane only. Feeds the solver's true/false result + original rule
text into `constrained_phrasing.txt`. Includes a post-hoc regex/number
check that the LLM's output doesn't introduce a number or condition that
wasn't in the solver's result — if it does, fall back to a canned
templated sentence instead of the LLM's phrasing.

### `src/core/schema.py`
Shared dataclasses: `Chunk`, `Rule`, `Finding`, `Fact`. Both `audit/` and
`live/` import from here and nowhere else in common, which is what keeps
the two pipelines decoupled.

### `src/core/rule_matching.py`
v1 matching: overlapping variable names/conditions between a policy rule
and a bot rule. Isolated here specifically because the spec flags this as
the loosest-specified part of Stage 4 — likely to need revision once real
data shows it's too loose or too strict.

### `src/api/*`
FastAPI app exposing:
- `POST /audit/run {company}` → runs Stages 1–6, returns a report id
- `GET /audit/report/{id}` → findings JSON for the dashboard
- `POST /chat/message {session_id, text}` → runs Stages 7–11, returns
  `{reply, lane, trust_verified, counterexample?}`
- `GET /chat/history/{session_id}`

### `src/cli/run_audit.py`
Thin wrapper so the audit pipeline is runnable without the web app at all
— useful for CI and for demoing genericity with a one-liner:
```
python -m src.cli.run_audit --company meridian_goods
python -m src.cli.run_audit --company northwind_travel
diff <(git status) ...   # prove src/ didn't change between runs
```

---

## 4. Frontend — what it actually looks like

Two pages, one small React app (Vite + Tailwind), talking to the FastAPI
backend over plain `fetch`. No Next.js, no server-side rendering — not
worth it for a 7-day POC.

### Page 1 — Audit Dashboard (`/audit`)

```
┌─────────────────────────────────────────────────────────────┐
│  Policy Auditor            [Company: Meridian Goods ▾]  [Run]│
├─────────────────────────────────────────────────────────────┤
│  Findings (8)      Filter: [All ▾]     Sort: severity ↓      │
│                                                                │
│  ┌───────────────────────────────────────────────────────┐  │
│  │ ⛔ CONTRADICTION                                        │  │
│  │ Policy: "Electronics may only be returned unopened..." │  │
│  │ Bot R2: "opened electronics accepted within 30 days"   │  │
│  │ Counterexample: item_category=electronics,             │  │
│  │   original_packaging=false, days_since_delivery=12     │  │
│  │   → policy says refund_eligible=false, bot says true   │  │
│  └───────────────────────────────────────────────────────┘  │
│  ┌───────────────────────────────────────────────────────┐  │
│  │ ⚠️  STALE     R4 — Late Return Store Credit             │  │
│  │ ⚪ ORPHANED   R8 — VIP Expedited Processing              │  │
│  │ ✅ MATCH      R1, R6                                     │  │
│  └───────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```
`FindingCard.tsx` renders one card per finding; `CounterexampleTable.tsx`
renders the Z3 variable assignment as a small key/value table so the
counterexample is legible, not a JSON dump. Switching the company
dropdown re-points at a different `data/<company>/` folder via the API —
this dropdown *is* the genericity demo.

### Page 2 — Live Chat (`/chat`)

```
┌─────────────────────────────────────────────────────────────┐
│  Support Chat — Meridian Goods                                │
├─────────────────────────────────────────────────────────────┤
│  Customer: My electronics order arrived 12 days ago, I opened │
│  it, can I return it?                                          │
│                                                                 │
│  ┌───────────────────────────────────────────────────────┐   │
│  │ ✅ VERIFIED            [trust badge]                    │   │
│  │ Based on our verified policy check, this item is not    │   │
│  │ eligible for a refund because the packaging must be     │   │
│  │ unopened.                                                │   │
│  └───────────────────────────────────────────────────────┘   │
│                                                                 │
│  [debug panel ▾]  lane: verified | rule: policy_014           │
│                    facts: {item_category: electronics,         │
│                    original_packaging: false, days: 12}        │
└─────────────────────────────────────────────────────────────┘
```
- `TrustBadge.tsx` — green "Verified" badge only on Stage 11 output.
- `LaneIndicator.tsx` — small collapsible debug strip showing which lane
  fired and why (for the pitch, not for real customers) — standard-lane
  replies render visually distinct (grey, "unverified, from policy
  document" label), handoff replies show a "connecting you to a team
  member" state.

**If you want to skip building a React app entirely for Day 1–2**, a
Streamlit single-file app can stand in for both pages faster, at the cost
of a less polished trust badge. Worth doing only if frontend time is the
constraint — the backend contract (`src/api/*`) is identical either way,
so this isn't a rewrite later, just a swap of what calls the API.

---

## 5. LLM provider config

`.env.example`:
```
LLM_PROVIDER=groq          # or: ollama
GROQ_API_KEY=
GROQ_MODEL=llama-3.3-70b-versatile
OLLAMA_HOST=http://localhost:11434
OLLAMA_MODEL=llama3.1:8b
```
`config/settings.yaml` holds per-stage temperature (low for Stages 2/3/7,
higher for Stage 11 phrasing and standard-lane answers), so temperature
tuning never touches Python.

---

## 6. What's still open / needs a decision before coding starts

- **Rule-matching strictness (Stage 4 input)** — overlap-on-variable-names
  v1 is the simplest thing that could work; flagged in the original spec
  as the most likely to need revision on real data.
- **Frontend: React vs Streamlit** — affects Day 1–2 time budget, doesn't
  affect backend design either way.
- **Groq vs Ollama as default** — Groq is faster and stronger for the demo
  but needs a free-tier API key and internet; Ollama is the fully-offline
  fallback. Recommend Groq as default, Ollama as documented fallback.

Once these are confirmed, next step is the actual code, module by module,
following this structure exactly.