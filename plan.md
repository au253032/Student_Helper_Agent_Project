# Plan: Student Helper Agent

Companion to `specs.md`. This is the technical implementation plan: components, dependency order, tasks, risks, and verification checkpoints.

Status: **Executed (v1, live-verified)** — see `tasks.md` execution log
Last updated: 2026-12-16

---

## 1. Guiding principles

- **Tools first.** Get the deterministic layer right before involving a model.
- **One concern per file.** `tools.py` has no model code; `agent.py` has no CLI code; `schemas.py` has no I/O.
- **Deterministic by default.** Every test that can run without an API key must do so.
- **Verify, then claim.** A task is done only when its verification step has actually run.
- **Small slices.** Each task touches ≤ 5 files and ends in a runnable state.

Current state: a draft implementation already exists. The plan treats that draft as **unverified input** and includes an audit step rather than assuming it is correct.

---

## 2. Component map

| Component | Responsibility | Depends on |
|---|---|---|
| `config` | Load `.env`, validate `OPENAI_API_KEY`, resolve `MODEL_NAME` | — |
| `schemas` | `StudySession` / `StudyPlan` + cross-field validation | — |
| `tools` | `course_schedule`, `define_term`, `study_hours` + sample data | — |
| `agent` | Build chat agent and plan agent; shared checkpointer; helpers | `config`, `schemas`, `tools` |
| `main` | CLI loop, `/plan`, `/reset`, `/exit`, error handling, rendering | `agent`, `config`, `schemas` |
| `tests` | Tool, schema, memory, and routing coverage | `tools`, `schemas`, `agent` |

Dependency direction is one-way: `schemas`/`tools`/`config` → `agent` → `main`. No cycles.

```
config ─┐
schemas ─┼──→ agent ──→ main
tools ───┘        ↑
                 tests
```

Build order: `config` → `schemas` → `tools` → `agent` → `main` → `tests` → docs.

---

## 3. Phases and checkpoints

| Phase | Scope | Checkpoint (must pass before next phase) |
|---|---|---|
| P0 | Environment + skeleton | Venv activates; deps install; `py_compile` passes |
| P1 | Tools | All tool unit tests pass; no model/network involved |
| P2 | Schemas | Validation tests pass; valid/invalid plans behave as specified |
| P3 | Agent + memory | Same-thread recall, cross-thread isolation, tool routing via fake model |
| P4 | Structured output | `response_format=StudyPlan` returns a validated object |
| P5 | CLI | Manual smoke test of chat, `/plan`, `/reset`, `/exit`, empty input |
| P6 | Tests + docs | Full `pytest` green; README matches actual behavior |

Phases P0–P2 are independent of the model provider. P3+ require LangChain installed; only P4's live check needs an API key (optional).

---

## 4. Task list

> This list is historical. Live status, dependencies, and verification results are tracked in `tasks.md`. All phases below were completed and later re-verified against a live model.

### Phase 0 — Environment and skeleton

- [ ] **T0.1 Confirm Python version and create venv**
  - Acceptance: `python --version` ≥ 3.11; `.venv` created and activated.
  - Verify: `.venv\Scripts\python --version` (Windows) / `source .venv/bin/activate && python --version`.
  - Files: none (environment only).

- [ ] **T0.2 Install dependencies from `requirements.txt`**
  - Acceptance: `pip install -r requirements.txt` exits 0; `pytest --version` and `python -c "import langchain, langgraph"` succeed.
  - Verify: the two commands above.
  - Files: `requirements.txt` (adjust only if a resolver conflict appears; ask first).

- [ ] **T0.3 Compile check the skeleton**
  - Acceptance: all modules compile.
  - Verify: `python -m py_compile config.py schemas.py tools.py agent.py main.py`.
  - Files: `config.py`, `schemas.py`, `tools.py`, `agent.py`, `main.py`.

### Phase 1 — Tools

- [ ] **T1.1 Confirm sample data shape and keys**
  - Acceptance: `COURSE_SCHEDULES` keys are `python`, `langchain`, `generative ai`; `AI_TERMS` includes `llm`, `token`, `embedding`, `rag`, `agent`, `tool calling`.
  - Verify: quick `python -c` import and key print.
  - Files: `tools.py`.

- [ ] **T1.2 Verify `course_schedule` behavior**
  - Acceptance: case-insensitive hit; unknown course returns a message naming the input and listing available courses; no invented data; empty input handled.
  - Verify: `pytest tests/test_tools.py -k course_schedule`.
  - Files: `tools.py`, `tests/test_tools.py`.

- [ ] **T1.3 Verify `define_term` behavior**
  - Acceptance: case-insensitive hit; unknown term lists glossary; empty input handled.
  - Verify: `pytest tests/test_tools.py -k define_term`.
  - Files: `tools.py`, `tests/test_tools.py`.

- [ ] **T1.4 Verify `study_hours` behavior**
  - Acceptance: `topics=5` → 10 hours at default; custom rate computes correctly; zero/negative/bool/non-int rejected with a message, never a raise.
  - Verify: `pytest tests/test_tools.py -k study_hours`.
  - Files: `tools.py`, `tests/test_tools.py`.

### Phase 2 — Schemas

- [ ] **T2.1 Confirm schema fields match `specs.md` §6.5**
  - Acceptance: `StudySession` has `day≥1`, `topic`, `hours>0`, `activity`; `StudyPlan` has optional `student_name`, `subject`, `total_hours>0`, `duration_days>0`, non-empty `sessions`, non-empty `tips`.
  - Verify: read model fields; run schema tests.
  - Files: `schemas.py`.

- [ ] **T2.2 Verify cross-field validation**
  - Acceptance: hour-sum mismatch rejected (0.01 tolerance); day > `duration_days` rejected; blank tip rejected; valid plan accepted; JSON round-trip equal.
  - Verify: `pytest tests/test_study_plan.py`.
  - Files: `schemas.py`, `tests/test_study_plan.py`.

### Phase 3 — Agent and memory

- [ ] **T3.1 Confirm `create_agent` signature for installed version**
  - Acceptance: the call uses the correct parameter names for the installed LangChain 1.x (`system_prompt` vs `prompt`) and `checkpointer`; no deprecation errors.
  - Verify: `python -c "import inspect, langchain.agents; print(inspect.signature(langchain.agents.create_agent))"` and a tiny build.
  - Files: `agent.py`.

- [ ] **T3.2 Build chat agent with tools + `InMemorySaver`**
  - Acceptance: `build_chat_agent()` returns an invokable agent; the three tools are bound; the required system prompt is verbatim.
  - Verify: fake-model invocation in `tests/test_memory.py`; prompt string compared to `specs.md` §12.
  - Files: `agent.py`.

- [ ] **T3.3 Verify same-thread recall**
  - Acceptance: after "Hi, I'm Ali.", a later "What is my name?" with the same `thread_id` returns Ali; no tool call is needed.
  - Verify: `pytest tests/test_memory.py -k same_thread`.
  - Files: `agent.py`, `tests/test_memory.py`.

- [ ] **T3.4 Verify cross-thread isolation**
  - Acceptance: the same question under a different `thread_id` does not return Ali.
  - Verify: `pytest tests/test_memory.py -k different_thread`.
  - Files: `agent.py`, `tests/test_memory.py`.

- [ ] **T3.5 Verify tool routing via tool-call messages**
  - Acceptance: the schedule question produces an `AIMessage.tool_calls` entry named `course_schedule`, and a `ToolMessage` with the sample schedule follows.
  - Verify: `pytest tests/test_memory.py -k tool_routing`.
  - Files: `tests/test_memory.py`.

### Phase 4 — Structured study plan

- [ ] **T4.1 Build plan agent with `response_format=StudyPlan`**
  - Acceptance: `build_study_plan_agent()` compiles; invoking it exposes `structured_response` as a `StudyPlan` (or a dict that validates).
  - Verify: fake-model or mocked structured result; real call only if a key is available.
  - Files: `agent.py`.

- [ ] **T4.2 Pass explicit chat context to the plan agent**
  - Acceptance: the request sent to the plan agent includes recent chat lines (student name, constraints) rather than relying on shared state.
  - Verify: inspect the constructed prompt in a unit test or a debug print.
  - Files: `main.py`, `agent.py`.

- [ ] **T4.3 Render readable plan + JSON**
  - Acceptance: output shows student, subject, duration, total hours, per-session lines, tips, then pretty JSON from `model_dump()`.
  - Verify: manual run of `/plan` with a fake plan object; snapshot the text.
  - Files: `main.py`.

- [ ] **T4.4 Enforce plan constraints from the request**
  - Acceptance: 5 days × 2 h yields `total_hours=10`, `duration_days=5`, session days ≤ 5, hours sum to 10.
  - Verify: schema validation + a mocked plan that violates a rule is rejected.
  - Files: `schemas.py`, `tests/test_study_plan.py`.

### Phase 5 — CLI

- [ ] **T5.1 Startup and config errors**
  - Acceptance: missing/invalid `OPENAI_API_KEY` prints a clear message and exits without a traceback; valid key starts the loop.
  - Verify: run with and without a key.
  - Files: `main.py`, `config.py`.

- [ ] **T5.2 Chat loop and empty input**
  - Acceptance: repeated questions work; empty input prints a hint and continues.
  - Verify: manual run; optional scripted stdin test.
  - Files: `main.py`.

- [ ] **T5.3 `/reset` and `/exit`**
  - Acceptance: `/reset` prints a new thread ID and subsequent name recall fails; `/exit` quits cleanly.
  - Verify: manual run.
  - Files: `main.py`.

- [ ] **T5.4 `/plan` flow and invalid inputs**
  - Acceptance: guided prompts collect subject/days/hours; invalid days/hours print a message and cancel without crashing; empty subject cancels.
  - Verify: manual run with valid and invalid values.
  - Files: `main.py`.

- [ ] **T5.5 Provider error handling**
  - Acceptance: an exception during invoke prints a friendly message with likely causes and does not dump a raw traceback.
  - Verify: temporarily use a bad `MODEL_NAME`; confirm the message.
  - Files: `main.py`.

### Phase 6 — Tests and documentation

- [ ] **T6.1 Run the full deterministic suite**
  - Acceptance: `pytest` green with no API key.
  - Verify: `pytest -q`; record the actual count.
  - Files: `tests/`.

- [ ] **T6.2 Align README with observed behavior**
  - Acceptance: setup, activation commands, model fallback, memory caveat, and example conversations match the app; no unrun-test claims.
  - Verify: read-through against `specs.md` §11 and §13.
  - Files: `README.md`.

- [ ] **T6.3 Optional: mark live integration tests**
  - Acceptance: any real-model test is `@pytest.mark.integration` and excluded from the default run.
  - Verify: `pytest -m "not integration"` and `pytest -m integration` (second only with a key).
  - Files: `tests/test_integration_live.py`, `pytest.ini`.
  - Status: implemented and run with a live key (3 passed).

---

## 5. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| `create_agent` parameter names differ across 1.x builds | Agent fails to build | T3.1 inspects the installed signature before relying on it |
| `openai:gpt-5.5` unavailable to the account | First run fails | README documents switching `MODEL_NAME`; config validates format; clear error message |
| Model ignores tools and answers from memory | Wrong/guessed schedules | System prompt forbids inventing data; tests assert tool routing; unknown inputs return explicit "unavailable" |
| Model returns a malformed plan | Crash or invalid output | Pydantic validation + re-validate path; friendly error with raw payload |
| Float rounding in hour sums | False validation failures | 0.01 tolerance in the validator |
| Memory assumed persistent | User surprise after restart | Startup hint + README section state it is process-local |
| Tests accidentally require network | CI/local flakiness | Fake `BaseChatModel`; integration marker for anything live |
| API key leaked into git | Security incident | `.gitignore` excludes `.env`; `.env.example` only has a placeholder |
| Shared checkpointer leaks state between agents | Cross-agent confusion | Context passed explicitly to the plan agent; tests isolate by `thread_id` |

---

## 6. Verification matrix

| Spec criterion | Automated check | Manual check |
|---|---|---|
| Q1 schedule + tool call | `test_memory.py::test_tool_routing...` (mocked) | Ask the schedule question live |
| Q1 tool output correctness | `test_tools.py::test_course_schedule_*` | — |
| Q2 term definition | `test_tools.py::test_define_term_*` | Ask "What is RAG?" live |
| Q3 10 hours for 5 topics | `test_tools.py::test_study_hours_default_rate` | Ask live |
| Q4 same-thread recall | `test_memory.py::test_memory_same_thread_recalls_name` | Tell name, then ask |
| Q5 valid 10-hour plan | `test_study_plan.py` + `/plan` render check | Run `/plan` live |
| Q6 unknown course | `test_tools.py::test_course_schedule_unknown_course` | Ask live |
| Q7 negative topics | `test_tools.py::test_study_hours_rejects_negative_topics` | Ask live |
| Q8 new-thread isolation | `test_memory.py::test_memory_different_thread...` | `/reset`, then ask name |
| Config failure | manual: run without key | — |
| Provider failure | manual: bad `MODEL_NAME` | — |

---

## 7. Parallel vs sequential work

- **Sequential:** T0.1 → T0.2 → T0.3; T1 → T2; T3.1 → T3.2 → T3.3/T3.4/T3.5; T4.1 → T4.2 → T4.3.
- **Parallelizable:** T1.2/T1.3/T1.4 (independent tools); T2.1/T2.2 (schema read + validation); T5.1–T5.5 once the agent exists; README drafting can start after P2.
- **Do not parallelize** schema changes with plan-agent work — the schema is the contract.

---

## 8. Rollback / recovery

- If a dependency upgrade breaks `create_agent`, pin the previously working version in `requirements.txt` (ask first) and note it in the README.
- If structured output is unreliable on the chosen model, keep the schema and switch models via `MODEL_NAME` before changing the architecture.
- If a task fails verification, do not mark it done; leave the checkbox open and record the failure in the final report.

---

## 9. Definition of done

- [x] All Phase 0–6 checkboxes complete or explicitly deferred with a reason.
- [x] `pytest` green with no API key; actual count reported.
- [x] `/plan`, `/reset`, `/exit`, and empty input verified manually.
- [x] All Q1–Q8 behaviors confirmed.
- [x] Q1–Q8 confirmed against the live model; integration suite green.
- [x] README and `specs.md` consistent with the shipped code.
- [x] No secrets committed; `.env` ignored.
- [x] Final report states exactly what ran, what passed, and what was skipped (with cause).

---

## 10. Open decisions blocking implementation

These come from `specs.md` §14 and should be resolved before P3/P4:

1. Plan agent with or without tools?
2. `/plan` guided prompts only, or also one-line input?
3. Default model: `openai:gpt-5.5` or a widely available fallback?
4. Live integration tests in-repo behind a marker, or out of scope?
