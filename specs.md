# Spec: Student Helper Agent

Status: **Implemented (v1)** — see `tasks.md` for the execution log
Owner: Student Helper project
Last updated: 2026-12-16

---

## 1. Objective

Build a beginner-friendly **Student Helper Agent** that a student can talk to in a terminal. The agent answers four core question types and produces one structured artifact:

1. **Class timing** — "When is the LangChain class?"
2. **AI terminology** — "What is RAG?"
3. **Study-hour estimation** — "How many hours do I need for 5 topics?"
4. **Conversation memory** — "What is my name?" (within the same session)
5. **Structured study plan** — "Create a 5-day plan for LangChain, 2 hours/day."

### Why

The project doubles as a teaching example for LangChain 1.x. A student should be able to read each file and understand:

- what a tool is and why the model calls one,
- how `create_agent` wires a model, tools, and a system prompt,
- how LangGraph checkpointer + `thread_id` gives per-conversation memory,
- how Pydantic structured output turns a free-form model reply into validated data.

### Non-goals

- Web UI, authentication, database, or production deployment.
- Real university timetable integration.
- Persistent memory across process restarts.
- Multi-user concurrency beyond isolated thread IDs in one process.

---

## 2. Assumptions (confirm or correct before implementation)

1. The app is **single-process, local CLI** only.
2. Sample schedules and glossary terms are acceptable, clearly labeled as sample data.
3. The learner runs Python 3.11+ in a virtual environment with internet access for the OpenAI API.
4. `openai:gpt-5.5` is the reference model ID; if unavailable to the account, the user changes `MODEL_NAME` in `.env`. The spec does not require that exact model to exist.
5. One student = one `thread_id` per app session; `/reset` creates a new thread.
6. Tests must run without a live API key unless explicitly marked as integration tests.
7. "Tool called" is verified through tool-call messages, not by matching answer text.

---

## 3. Tech stack

| Layer | Choice |
|---|---|
| Language | Python 3.11+ |
| Agent framework | LangChain 1.x (`create_agent`, `@tool`) |
| Memory | LangGraph `InMemorySaver` checkpointer |
| Model provider | `langchain-openai` via `init_chat_model` / provider:model string |
| Structured output | Pydantic v2 models passed as `response_format` |
| Env config | `python-dotenv` |
| Tests | `pytest` |

Dependency ranges are declared in `requirements.txt`. No secrets are committed.

---

## 4. Commands

```bash
# Create and activate a virtual environment
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# Windows CMD:
.venv\Scripts\activate.bat
# macOS / Linux:
source .venv/bin/activate

# Install
pip install -r requirements.txt

# Configure
cp .env.example .env        # macOS/Linux
Copy-Item .env.example .env # Windows PowerShell
# then edit .env: OPENAI_API_KEY, MODEL_NAME

# Run
python main.py

# Test (deterministic, no API key needed)
pytest

# Optional live integration tests (requires API key)
pytest -m integration
```

Compile check:

```bash
python -m py_compile config.py schemas.py tools.py agent.py main.py
```

---

## 5. Project structure

```text
student-helper-agent/
├── main.py                # CLI loop, commands, plan display
├── agent.py               # chat agent + structured plan agent + memory helpers
├── tools.py               # @tool functions and labeled sample data
├── schemas.py             # StudyPlan / StudySession Pydantic models
├── config.py              # .env loading and settings validation
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
├── specs.md               # this document
└── tests/
    ├── __init__.py
    ├── test_config.py     # settings/env validation
    ├── test_tools.py      # deterministic tool tests
    ├── test_memory.py     # mocked model: memory isolation + tool routing
    └── test_study_plan.py # schema validation + structured plan tests
```

---

## 6. Functional requirements

### 6.1 Tool: `course_schedule(course_name: str) -> str`

- Returns class days, time, and location from labeled sample data.
- Lookup is **case-insensitive** and whitespace-normalized.
- Sample courses: **Python Programming**, **LangChain Fundamentals**, **Generative AI**.
- Unknown course → friendly message naming the course, listing available sample courses, and stating that official data should be checked. **Must not invent a schedule.**
- Empty/non-string input → ask for a course name.

### 6.2 Tool: `define_term(term: str) -> str`

- Explains an AI term in beginner-friendly language with a short example.
- Lookup is case-insensitive and whitespace-normalized.
- Sample terms: **LLM**, **token**, **embedding**, **RAG**, **agent**, **tool calling**.
- Unknown term → say it is not in the sample glossary, list available terms, and advise checking with an instructor. **Must not invent a definition.**
- Empty/non-string input → ask for a term.

### 6.3 Tool: `study_hours(topics: int, hours_per_topic: float = 2.0) -> str`

- Computes `total = topics * hours_per_topic`.
- `topics` must be a positive integer; `hours_per_topic` must be a positive number.
- Rejects zero, negative, boolean, and wrong-type inputs with a readable message; must not raise.
- Output states the calculation and reminds the student the result is an estimate.
- Default rate (`2.0`) is explicitly labeled as a default estimate.

### 6.4 Chat agent and memory

- Built with `create_agent` using:
  - configurable provider:model string (`MODEL_NAME`),
  - the three tools,
  - the required teacher system prompt (verbatim in §12),
  - shared `InMemorySaver` checkpointer.
- Every invocation passes `config={"configurable": {"thread_id": <id>}}`.
- Same `thread_id` must recall the student's name and prior context **without a tool call**.
- Different `thread_id` must not recall another student's name.
- `/reset` starts a new `thread_id`.
- The app must state (README + startup hint) that `InMemorySaver` is temporary and process-local and is lost on restart.

### 6.5 Structured study plan

Pydantic schema (validated in `schemas.py`):

```python
class StudySession(BaseModel):
    day: int = Field(ge=1)
    topic: str
    hours: float = Field(gt=0)
    activity: str

class StudyPlan(BaseModel):
    student_name: str | None = None
    subject: str
    total_hours: float = Field(gt=0)
    duration_days: int = Field(gt=0)
    sessions: list[StudySession]
    tips: list[str]
```

Validation rules:

- `sessions` is non-empty.
- `sum(session.hours) == total_hours` (tolerance 0.01).
- `max(session.day) <= duration_days`.
- `tips` is non-empty and no tip is blank.

Behavior:

- A **separate** agent is configured with `response_format=StudyPlan`; the validated object is read from `structured_response`.
- Ordinary chat does not return `StudyPlan`.
- When the plan agent runs, relevant chat context (student name, preferences, constraints) is explicitly passed in the prompt.
- If essential info is missing, the agent asks or labels its assumptions in `tips`.
- The CLI displays a readable plan **and** its JSON (`plan.model_dump()`).
- `total_hours` respects a stated daily time limit (e.g., 5 days × 2 h = 10 h).

### 6.6 CLI

- Generates a unique thread ID at startup.
- Loops on natural-language input.
- `/plan` — guided prompts for subject, days, hours/day, optional constraints, then prints the plan.
- `/reset` — new thread ID; previous memory is not carried over.
- `/exit` — quits.
- Empty input → friendly prompt, no crash.
- Missing API key / provider errors / invalid input → clear message, no traceback dumped on the user.

---

## 7. Architecture

```mermaid
flowchart LR
    S[Student] <--> A[LangChain create_agent]
    A <--> T1[course_schedule]
    A <--> T2[define_term]
    A <--> T3[study_hours]
    A <--> M[InMemorySaver + thread_id]
    A --> P[Structured StudyPlan]
```

Two agents share one `InMemorySaver`:

- **chat agent** — tools + memory, no `response_format`.
- **plan agent** — `response_format=StudyPlan`, receives explicit chat context.

---

## 8. Code style

- Type hints on every public function.
- Docstrings explaining purpose, args, and return value.
- Small pure functions; sample data declared as module-level dicts.
- Tools never raise for bad user input; they return a readable string.
- No API keys or secrets in code.
- Prefer explicit imports over wildcard imports.

Example of the expected style:

```python
@tool
def study_hours(topics: int, hours_per_topic: float = 2.0) -> str:
    """Estimate total study hours based on the number of topics."""
    if topics <= 0:
        return "Invalid input: 'topics' must be greater than 0."
    total = topics * hours_per_topic
    return f"{topics} topic(s) x {hours_per_topic:g} hour(s) = {total:g} hour(s) total."
```

---

## 9. Testing strategy

| Test file | What it covers | API key? |
|---|---|---|
| `tests/test_config.py` | Missing/placeholder key, provider:model format, valid settings | No |
| `tests/test_tools.py` | Known/unknown lookups, case-insensitivity, default/custom study rate, invalid inputs | No |
| `tests/test_study_plan.py` | Field constraints, hour-sum rule, day-range rule, empty tips, JSON round-trip, structured agent, CLI plan flow | No |
| `tests/test_memory.py` | Same-thread recall, cross-thread isolation, tool routing via tool-call messages, context passing, using a fake `BaseChatModel` | No |

Rules:

- Deterministic unit tests for tools and schemas.
- Agent/memory tests use a fake chat model; no network calls.
- Tool routing is asserted from `AIMessage.tool_calls`, not answer text.
- Live model checks, if added, are marked `@pytest.mark.integration` and documented as optional.
- Report actual executed results; never claim unrun tests passed.

---

## 10. Boundaries

**Always**
- Validate tool inputs and return readable errors.
- Pass `thread_id` on every agent invocation.
- Keep chat responses separate from structured plan responses.
- Keep `.env` out of version control.
- Run deterministic tests before claiming the project works.

**Ask first**
- Adding a new dependency.
- Changing the `StudyPlan` schema.
- Replacing sample schedules with real data.
- Switching the default model.

**Never**
- Hardcode or commit API keys.
- Fabricate class schedules or term definitions.
- Mark a test as passing without running it.
- Silently swallow provider errors with no user-visible message.

---

## 11. Acceptance criteria

| # | Student input | Expected behavior |
|---|---|---|
| Q1 | "Hi, I'm Ali. When is the LangChain class?" | Calls `course_schedule`; answers from sample data. |
| Q2 | "What is RAG?" | Calls `define_term`; gives a simple explanation. |
| Q3 | "How many hours do I need for 5 topics?" | Calls `study_hours`; returns 10 hours at the default rate. |
| Q4 | "What is my name?" (same thread) | Recalls "Ali" without a tool call. |
| Q5 | "Create a 5-day study plan for LangChain, 2 hours per day." | Returns a valid `StudyPlan` totaling 10 hours over 5 days. |
| Q6 | "When is the unknown course?" | Reports that schedule data is unavailable; does not invent one. |
| Q7 | "Estimate study hours for -3 topics." | Returns a validation message; does not crash. |
| Q8 | "What is my name?" (new thread) | Does not recall Ali. |

---

## 12. Required system prompt (chat agent)

> You are a friendly and patient AI teacher and student helper. Explain concepts in simple language and provide practical examples when useful. Use course_schedule for class timing questions, define_term for AI terminology, and study_hours for study-time calculations. Remember the student's name and relevant details from the conversation. Never invent class schedules or pretend that unknown information is available. Ask for clarification when required. Keep answers concise, supportive, and accurate.

The plan agent uses a sibling prompt that adds the study-plan constraints (hour sum, day range, stated time limits, labeled assumptions) while keeping the same teaching tone.

---

## 13. Success criteria (definition of done)

- [ ] All files in §5 exist and run.
- [ ] `pip install -r requirements.txt` succeeds in a clean venv.
- [ ] `python main.py` starts, accepts chat, and exits cleanly.
- [ ] All eight acceptance criteria behave as specified.
- [ ] `pytest` passes with no live API key.
- [ ] README documents setup, activation for Windows and macOS/Linux, model fallback guidance, memory limitations, and example conversations.
- [ ] No secrets, `.env`, venvs, or caches are committed.
- [ ] Test results reported are from actual runs.

---

## 14. Open questions

1. Should the plan agent also get tool access, or remain tool-free for reliability? (Current draft: tools available, but structured output is the priority.)
2. Should `/plan` accept a one-line request (e.g., `/plan LangChain 5 days 2h`) in addition to the guided prompts?
3. Is `openai:gpt-5.5` the intended default, or should the default be a widely available model to reduce first-run failures?
4. Should live integration tests ship in the repo behind a marker, or stay out of scope?

---

## 15. Implementation stages

1. **Tools** — implement and unit-test the three `@tool` functions.
2. **Agent + memory** — `create_agent`, teacher prompt, `InMemorySaver`, `thread_id` config.
3. **Structured output** — `StudyPlan` schema + `response_format` agent.
4. **CLI** — `/plan`, `/reset`, `/exit`, error handling.
5. **Tests + docs** — deterministic tests, README, example conversations.
