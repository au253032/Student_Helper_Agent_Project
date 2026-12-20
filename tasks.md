# Tasks: Student Helper Agent

Canonical execution backlog. Derived from `specs.md` and `plan.md`.
Supersedes `task.md` (kept only as a pointer).

Rules:
- Mark a task done **only after its verify step has actually run**.
- Each task ≤ 5 files and leaves the project runnable.
- Order follows dependencies, not perceived importance.
- If blocked, mark `[!]`, write the reason, and move on to a non-dependent task.

Status: `[ ]` todo · `[~]` in progress · `[x]` done · `[!]` blocked

---

## 0. Decisions (block P3/P4)

| ID | Decision | Default if no answer | Status |
|---|---|---|---|
| D1 | Plan agent with tools or tool-free? | Tools available; structured output prioritized | `[x]` |
| D2 | `/plan` guided prompts only, or one-line input too? | Guided prompts only | `[x]` |
| D3 | Default model `openai:gpt-5.5` or widely available fallback? | Keep spec value, document fallback | `[x]` |
| D4 | Live integration tests in-repo behind a marker? | Out of scope, documented | `[x]` |

---

## 1. Task graph

```
T0.1 → T0.2 → T0.3
                  ├→ T1.1 → T1.2 ─┐
                  │        T1.3 ─┼→ T2.1 → T2.2
                  │        T1.4 ─┘
                  └→ T3.1 → T3.2 → T3.3
                                  ├→ T3.4
                                  └→ T3.5
                                             T4.1 → T4.2 → T4.3 → T4.4
                                                                  ↓
                                              T5.1 → T5.2 → T5.3 → T5.4 → T5.5
                                                                  ↓
                                                         T6.1 → T6.2 → T6.3
```

Parallel-safe: T1.2/T1.3/T1.4 · T5.* once T3 green · README draft after P2.

---

## P0 — Environment and skeleton

### `[x] T0.1` Confirm Python ≥ 3.11 and create venv
- **Depends on:** —
- **Acceptance:** `python --version` is 3.11+; `.venv` exists and activates.
- **Verify:** `.venv\Scripts\python --version` (Windows) / `python --version` after activation.
- **Files:** none.
- **Notes:** If only 3.14 is present, record it and continue; flag any dependency that lacks 3.14 wheels.

### `[x] T0.2` Install dependencies
- **Depends on:** T0.1
- **Acceptance:** install exits 0; `pytest --version` works; `python -c "import langchain, langgraph, langchain_openai"` succeeds.
- **Verify:** `pip install -r requirements.txt` then the two checks.
- **Files:** `requirements.txt`.
- **Notes:** Any version change is a "ask first" boundary.

### `[x] T0.3` Compile the skeleton
- **Depends on:** T0.2
- **Acceptance:** every module compiles.
- **Verify:** `python -m py_compile config.py schemas.py tools.py agent.py main.py`.
- **Files:** `config.py`, `schemas.py`, `tools.py`, `agent.py`, `main.py`.

---

## P1 — Tools

### `[x] T1.1` Confirm sample data keys
- **Depends on:** T0.3
- **Acceptance:** courses = `python`, `langchain`, `generative ai`; terms = `llm`, `token`, `embedding`, `rag`, `agent`, `tool calling`.
- **Verify:** `python -c "from tools import COURSE_SCHEDULES, AI_TERMS; print(sorted(COURSE_SCHEDULES)); print(sorted(AI_TERMS))"`.
- **Files:** `tools.py`.

### `[x] T1.2` `course_schedule` behavior
- **Depends on:** T1.1
- **Acceptance:** case-insensitive hit; unknown course names the input and lists available courses; no invented data; empty input handled.
- **Verify:** `pytest tests/test_tools.py -k course_schedule`.
- **Files:** `tools.py`, `tests/test_tools.py`.

### `[x] T1.3` `define_term` behavior
- **Depends on:** T1.1
- **Acceptance:** case-insensitive hit; unknown term lists glossary; empty input handled.
- **Verify:** `pytest tests/test_tools.py -k define_term`.
- **Files:** `tools.py`, `tests/test_tools.py`.

### `[x] T1.4` `study_hours` behavior
- **Depends on:** T1.1
- **Acceptance:** 5 topics → 10 h at default; custom rate correct; zero/negative/bool/non-int rejected with a message, never a raise.
- **Verify:** `pytest tests/test_tools.py -k study_hours`.
- **Files:** `tools.py`, `tests/test_tools.py`.

---

## P2 — Schemas

### `[x] T2.1` Schema fields match spec §6.5
- **Depends on:** T1.2, T1.3, T1.4
- **Acceptance:** `StudySession(day≥1, topic, hours>0, activity)`; `StudyPlan(student_name?, subject, total_hours>0, duration_days>0, sessions, tips)`.
- **Verify:** read models; `pytest tests/test_study_plan.py -k valid`.
- **Files:** `schemas.py`.

### `[x] T2.2` Cross-field validation
- **Depends on:** T2.1
- **Acceptance:** hour-sum mismatch rejected (±0.01); day > duration rejected; blank tip rejected; valid plan accepted; JSON round-trip equal.
- **Verify:** `pytest tests/test_study_plan.py`.
- **Files:** `schemas.py`, `tests/test_study_plan.py`.

---

## P3 — Agent and memory

### `[x] T3.1` Inspect installed `create_agent` signature
- **Depends on:** T0.3
- **Acceptance:** confirm parameter names (`system_prompt` vs `prompt`), `checkpointer`, and `response_format`.
- **Verify:** `python -c "import inspect, langchain.agents; print(inspect.signature(langchain.agents.create_agent))"`.
- **Files:** `agent.py`.

### `[x] T3.2` Build chat agent (tools + `InMemorySaver`)
- **Depends on:** T3.1
- **Acceptance:** agent builds and invokes; three tools bound; system prompt matches spec §12 verbatim.
- **Verify:** `pytest tests/test_memory.py` (fake model); compare prompt to `specs.md`.
- **Files:** `agent.py`.

### `[x] T3.3` Same-thread recall
- **Depends on:** T3.2
- **Acceptance:** "Hi, I'm Ali." then "What is my name?" on one `thread_id` returns Ali; no tool call.
- **Verify:** `pytest tests/test_memory.py -k same_thread`.
- **Files:** `agent.py`, `tests/test_memory.py`.

### `[x] T3.4` Cross-thread isolation
- **Depends on:** T3.2
- **Acceptance:** the same question on a different `thread_id` does not return Ali.
- **Verify:** `pytest tests/test_memory.py -k different_thread`.
- **Files:** `agent.py`, `tests/test_memory.py`.

### `[x] T3.5` Tool routing via tool-call messages
- **Depends on:** T3.2
- **Acceptance:** schedule question emits `AIMessage.tool_calls[name="course_schedule"]`; a `ToolMessage` with sample data follows.
- **Verify:** `pytest tests/test_memory.py -k tool_routing`.
- **Files:** `tests/test_memory.py`.

---

## P4 — Structured study plan

### `[x] T4.1` Plan agent with `response_format=StudyPlan`
- **Depends on:** T3.2, D1
- **Acceptance:** agent builds; `structured_response` is a `StudyPlan` (or dict that validates).
- **Verify:** mocked structured result; real call only if a key exists.
- **Files:** `agent.py`.

### `[x] T4.2` Pass explicit chat context to the plan agent
- **Depends on:** T4.1
- **Acceptance:** request includes recent chat lines (name, constraints); does not rely on shared state alone.
- **Verify:** inspect the composed prompt in a unit test or debug print.
- **Files:** `main.py`, `agent.py`.

### `[x] T4.3` Render readable plan + JSON
- **Depends on:** T4.1
- **Acceptance:** shows student, subject, duration, total hours, sessions, tips, then JSON from `model_dump()`.
- **Verify:** manual `/plan` run with a sample plan.
- **Files:** `main.py`.

### `[x] T4.4` Enforce request constraints
- **Depends on:** T4.2, T4.3, T2.2
- **Acceptance:** 5 days × 2 h → `total_hours=10`, `duration_days=5`, days ≤ 5, hours sum to 10; a violating mocked plan is rejected.
- **Verify:** `pytest tests/test_study_plan.py` + manual `/plan`.
- **Files:** `schemas.py`, `tests/test_study_plan.py`.

---

## P5 — CLI

### `[x] T5.1` Config errors
- **Depends on:** T4.1
- **Acceptance:** missing/placeholder key prints a clear message and exits without traceback; valid key starts the loop.
- **Verify:** run with and without `OPENAI_API_KEY`.
- **Files:** `main.py`, `config.py`.

### `[x] T5.2` Chat loop + empty input
- **Depends on:** T5.1
- **Acceptance:** repeated questions work; empty input prints a hint and continues.
- **Verify:** manual run.
- **Files:** `main.py`.

### `[x] T5.3` `/reset` and `/exit`
- **Depends on:** T5.2
- **Acceptance:** `/reset` prints a new thread ID and name recall then fails; `/exit` quits cleanly.
- **Verify:** manual run.
- **Files:** `main.py`.

### `[x] T5.4` `/plan` flow + invalid inputs
- **Depends on:** T5.2, D2
- **Acceptance:** collects subject/days/hours; invalid days/hours cancel with a message; empty subject cancels.
- **Verify:** manual run with valid and invalid values.
- **Files:** `main.py`.

### `[x] T5.5` Provider error handling
- **Depends on:** T5.2
- **Acceptance:** invoke exception prints a friendly message with likely causes; no raw traceback.
- **Verify:** temporarily set a bad `MODEL_NAME`.
- **Files:** `main.py`.

---

## P6 — Tests and docs

### `[x] T6.1` Full deterministic suite
- **Depends on:** T2.2, T3.5, T4.4, T5.*
- **Acceptance:** `pytest` green with no API key; record actual pass/fail/skip counts.
- **Verify:** `pytest -q`.
- **Files:** `tests/`.

### `[x] T6.2` README matches behavior
- **Depends on:** T6.1
- **Acceptance:** setup, activation, model fallback, memory caveat, and examples match the app; no unrun-test claims.
- **Verify:** read-through against spec §11 and §13.
- **Files:** `README.md`.

### `[x] T6.3` Live integration tests behind a marker
- **Depends on:** D4, T6.1
- **Acceptance:** real-model tests are `@pytest.mark.integration` and excluded by default; explicit run passed against the live key.
- **Verify:** `pytest -q` (deselects them) and `pytest -m integration -q` (3 passed).
- **Files:** `tests/test_integration_live.py`, `pytest.ini`.
- **Notes:** D4 was revisited once a real key existed; tests skip cleanly when no key is configured.

---

## P7 — Streamlit web UI (added after v1)

### `[x] T7.1` Share conversation and plan logic
- **Depends on:** T6.1
- **Acceptance:** thread IDs, chat-context extraction, tool-call collection, plan request, and Markdown rendering live in `conversation.py` / `plan_helpers.py`; CLI behavior unchanged.
- **Verify:** `pytest -q` (existing CLI/memory tests still pass).
- **Files:** `conversation.py`, `plan_helpers.py`, `main.py`.

### `[x] T7.2` Build the Streamlit app
- **Depends on:** T7.1
- **Acceptance:** chat with tool captions, new conversation, plan form (subject/days/hours/constraints), plan + JSON + download; secrets bridged from `st.secrets`; missing config shows a clear message.
- **Verify:** `streamlit run streamlit_app.py` + Streamlit agent API load/reset/form validation.
- **Files:** `streamlit_app.py`, `requirements.txt`, `.streamlit/secrets.toml.example`.

### `[x] T7.3` Web UI tests
- **Depends on:** T7.2
- **Acceptance:** helper tests plus an `AppTest` smoke test that builds the app with a fake key and no network calls.
- **Verify:** `pytest -q` — **36 passed, 3 deselected**.
- **Files:** `tests/test_streamlit_app.py`.

### `[ ] T7.4` Deploy to Streamlit Community Cloud
- **Depends on:** T7.2, T7.3
- **Acceptance:** public app URL backed by `Muhammadaliakmal/student-hepler` with `OPENAI_API_KEY` and `MODEL_NAME` in Secrets.
- **Verify:** open the deployed URL and run Q1/Q5.
- **Files:** none.
- **Notes:** Code and docs are ready; deployment requires the owner's GitHub OAuth in the Streamlit Cloud browser UI.

---

## Acceptance tracker (Q1–Q8)

| # | Behavior | Task(s) | Verified |
|---|---|---|---|
| Q1 | Schedule question uses `course_schedule` | T1.2, T3.5 | `[x]` |
| Q2 | "What is RAG?" uses `define_term` | T1.3 | `[x]` |
| Q3 | 5 topics → 10 hours | T1.4 | `[x]` |
| Q4 | Same-thread name recall | T3.3 | `[x]` |
| Q5 | 5-day, 10-hour valid plan | T4.1–T4.4 | `[x]` |
| Q6 | Unknown course handled | T1.2 | `[x]` |
| Q7 | Negative topics handled | T1.4 | `[x]` |
| Q8 | New thread forgets name | T3.4 | `[x]` |

---

## Definition of done

- [x] P0–P6 tasks complete or explicitly deferred with a reason.
- [x] `pytest` green without an API key; actual counts reported.
- [x] `/plan`, `/reset`, `/exit`, empty input verified manually.
- [x] Q1–Q8 confirmed.
- [x] Q1–Q8 also confirmed against the live model; integration suite green.
- [x] `README.md`, `specs.md`, `plan.md` consistent with shipped code.
- [x] No secrets committed; `.env` ignored.
- [x] Final report states what ran, what passed, what was skipped and why.


---

## Execution log

- **2026-12-16** — venv created (Python 3.14.7); dependencies installed: langchain 1.7.0, langgraph 1.3.3, langchain-openai 1.8.10, pytest 8.4.2.
- `create_agent` signature confirmed: `system_prompt`, `checkpointer`, `response_format` are supported.
- `python -m py_compile config.py schemas.py tools.py agent.py main.py` — pass.
- `pytest -q` — **29 passed** (deterministic suite, no key).
- CLI checks: missing-key error, `/exit`, `/reset`, and empty input all verified.
- Deterministic fake-model tests cover agent, memory, tool routing, and structured output.
- D1–D4 defaults applied; T6.3 deferred at that point (live integration tests out of scope).
- **2026-12-16 (live key added)** — API key validated against `GET /v1/models` (HTTP 200, 94 models); `gpt-5.5` is available on the account. `.env` now pins `MODEL_NAME=openai:gpt-5.5`. A stray shell `MODEL_NAME=llama3-8b-8192` was found; it overrides `.env`, so live runs were executed with it unset (README already documents this precedence).
- Live acceptance run (`openai:gpt-5.5`): Q1 called `course_schedule`; Q2 called `define_term`; Q3 called `study_hours` and returned 10 hours; Q4 recalled "Ali" in-thread; Q6 called `course_schedule` and reported missing data without inventing a schedule; Q7 rejected negative topics without crashing; Q8 on a new thread did not recall "Ali"; Q5 returned a validated `StudyPlan` (5 days, 10.0 h, session sum 10.0, name carried from context).
- Live CLI smoke test (scripted stdin): chat → `/plan` (readable plan + JSON) → name still remembered → `/reset` → name forgotten → `/exit`. A Windows cp1252 `UnicodeEncodeError` on emoji output was found and fixed (`configure_console()` reconfigures stdout/stderr to UTF-8 with replacement); the CLI loop also no longer lets an unexpected exception dump a traceback.
- T6.3 implemented: `tests/test_integration_live.py` + `pytest.ini` (marker `integration`, excluded by default).
- `pytest -q` — **30 passed, 3 deselected** (adds the console-encoding regression test).
- `pytest -m integration -q` — **3 passed, 29 deselected** against the live key.
- **2026-12-16 (Streamlit UI)** — added `streamlit_app.py` plus shared `conversation.py` and `plan_helpers.py`; CLI refactored onto the shared helpers with no behavior change.
- Streamlit runtime check (agent API, port 8765): app loaded `ready` with no console warnings; "New conversation" trigger reset the thread; an empty-subject plan submit rendered the inline validation error without calling the model.
- `pytest -q` — **36 passed, 3 deselected**.
- Deployment pending: Streamlit Community Cloud requires the repo owner's browser OAuth; repo, `requirements.txt` (`streamlit>=1.68`), and secrets template are ready.
