# Student Helper Agent

A beginner-friendly **Student Helper Agent** built with Python, LangChain 1.x, and LangGraph. It can:

- answer class timing questions (using a tool),
- explain AI terms in simple language (using a tool),
- estimate study hours (using a tool),
- remember student details within a conversation (using memory + `thread_id`),
- generate a structured study plan (validated with Pydantic).

The project uses **sample data** for schedules and term definitions. Replace the sample schedules with real timetable data before using it with real students.

## Architecture

```mermaid
flowchart LR
    S[Student] <--> A[LangChain create_agent]
    A <--> T1[course_schedule]
    A <--> T2[define_term]
    A <--> T3[study_hours]
    A <--> M[InMemorySaver + thread_id]
    A --> P[Structured StudyPlan]
```

### How it works

1. **Tools (`tools.py`)**  
   Three `@tool` functions handle specific tasks:
   - `course_schedule(course_name)` looks up class days/times from sample data.
   - `define_term(term)` explains AI terms from a small glossary.
   - `study_hours(topics, hours_per_topic=2.0)` calculates total study time.

2. **Agent + memory (`agent.py`)**  
   The chat agent is created with `create_agent(...)`, the three tools, a friendly teacher system prompt, and an `InMemorySaver` checkpointer.  
   Memory is scoped by `thread_id`:
   - same `thread_id` = same conversation memory,
   - different `thread_id` = isolated conversation.

3. **Structured output (`schemas.py` + `agent.py`)**  
   A separate structured agent uses `response_format=StudyPlan` to return a validated Pydantic object. It runs on its own short-lived thread and receives the relevant chat context explicitly, so plan generation does not pollute the chat conversation memory. The CLI displays both a readable plan and its JSON.

4. **CLI (`main.py`)**  
   A simple terminal app for chatting, creating plans (`/plan`), resetting memory (`/reset`), and exiting (`/exit`).

5. **Web UI (`streamlit_app.py`)**  
   A browser interface with chat, tool-use captions, a study-plan form, and JSON download. It connects to the FastAPI backend (`api.py`), which runs the agent and keeps temporary conversation memory.

## Implementation stages (beginner-friendly)

1. **Step 1 — Tools:** implement and test the three tool functions first.
2. **Step 2 — Agent + memory:** create the chat agent with `create_agent` and `InMemorySaver`.
3. **Step 3 — Structured output:** define `StudyPlan`/`StudySession` schemas and a structured-output agent.
4. **Step 4 — CLI + tests + docs:** wire everything into a chat app, add tests, and document setup.

## Project structure

```text
student-helper-agent/
├── streamlit_app.py       # Streamlit web UI (deployable)
├── main.py                # CLI chat app
├── agent.py               # Agent builders (chat + structured plan)
├── conversation.py        # Shared thread/context/message helpers
├── plan_helpers.py        # Shared plan request + Markdown rendering
├── tools.py               # @tool functions and sample data
├── schemas.py             # Pydantic StudyPlan models
├── config.py              # .env/settings loading
├── requirements.txt       # Python dependencies
├── .streamlit/
│   └── secrets.toml.example # Streamlit secrets template
├── .gitignore             # Keeps secrets/caches out of git
├── README.md              # This file
├── pytest.ini             # Test config (integration marker excluded by default)
└── tests/
    ├── __init__.py
    ├── test_config.py     # Settings/env validation tests
    ├── test_tools.py      # Deterministic tool tests
    ├── test_memory.py     # Mocked memory/tool-routing tests
    ├── test_study_plan.py # Schema + structured plan tests
    ├── test_cli.py        # Console-encoding regression test
    ├── test_streamlit_app.py # Web UI + shared helper tests
    └── test_integration_live.py # Opt-in real-model tests
```

## Setup

### 1. Create and activate a virtual environment

**Windows (PowerShell):**
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

**Windows (Command Prompt):**
```bat
python -m venv .venv
.venv\Scripts\activate.bat
```

**macOS / Linux:**
```bash
python -m venv .venv
source .venv/bin/activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure environment variables

Copy the example file and add your API key:

Create a file named `.env` in the project folder and add:

```dotenv
OPENAI_API_KEY=your_real_api_key_here
MODEL_NAME=openai:gpt-5.5
```

Notes:
- `MODEL_NAME` is a LangChain provider:model string. The reference design uses `openai:gpt-5.5`.
- If `openai:gpt-5.5` is not available on your account, change `MODEL_NAME` to a supported model (for example `openai:gpt-4o-mini` or another model you have access to).
- Never commit your real `.env` file.
- **Environment variables already set in your shell take precedence over `.env`.** Check for an existing `MODEL_NAME` (PowerShell: `$env:MODEL_NAME`, macOS/Linux: `echo $MODEL_NAME`) and unset it if it points at a different provider/model.

### 4. Run the CLI

```bash
python main.py
```

### 5. Run the web app locally

Start the backend in one terminal, then start Streamlit in a second terminal:

```bash
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

```bash
streamlit run streamlit_app.py
```

Open `http://localhost:8501`. The backend reads `.env`; the UI connects to
`http://127.0.0.1:8000` by default. Set `BACKEND_URL` on the Streamlit host
when the backend runs elsewhere. Conversation memory is lost on backend restart.

### 6. Run tests

```bash
pytest
```

The default suite is deterministic and does **not** need an API key: tools, settings validation, schema validation, memory isolation, tool routing, structured plan generation, CLI plan rendering, console encoding, and the Streamlit UI (via `AppTest`) are all covered with a fake chat model.

> Live-model tests are opt-in. They call the real provider, cost tokens, and are excluded from the default run:
>
> ```bash
> pytest -m integration
> ```
>
> They skip automatically when no real `OPENAI_API_KEY` is configured. Last verified run with `openai:gpt-5.5`: **36 passed, 3 deselected** for the default suite, and **3 passed** for `-m integration`.

## Deployment

See [DEPLOYMENT.md](DEPLOYMENT.md) for Vercel backend and Streamlit hosting
instructions. The backend requires a shared secret on Vercel; the Streamlit UI
must be hosted separately. In-memory sessions are not shared across Vercel
instances, so chat sessions may stop working or lose memory between requests.

## CLI commands

- `/plan` — create a structured study plan (the app will ask for subject/days/hours)
- `/reset` — start a new conversation (new `thread_id`, so previous memory is not used)
- `/exit` — quit

## Example conversations

### Q1 — Schedule question (uses `course_schedule` tool)

```text
You: Hi, I'm Ali. When is the LangChain class?
Assistant: Hi Ali! The LangChain Fundamentals class (sample data) is on Tuesday and Thursday, 2:00 PM - 3:30 PM, in Room 204 (AI Lab).
```

### Q2 — AI term definition (uses `define_term` tool)

```text
You: What is RAG?
Assistant: RAG (Retrieval-Augmented Generation) means the AI first retrieves relevant information from a knowledge source, then uses it to generate a better, more grounded answer. 
Example: A chatbot can search course notes before answering a student's question.
```

### Q3 — Study hours estimate (uses `study_hours` tool)

```text
You: How many hours do I need for 5 topics?
Assistant: Study time estimate (default estimate of 2 hours per topic): 5 topic(s) x 2 hour(s) per topic = 10 hour(s) total. This is an estimate; adjust based on topic difficulty and your pace.
```

### Q4 — Memory recall (same thread, no tool needed)

```text
You: What is my name?
Assistant: Your name is Ateeq.
```

### Q5 — Structured study plan (`/plan`)

```text
You: /plan
Subject/course: LangChain
How many days? (e.g., 5): 5
Hours per day? (e.g., 2): 2
Any constraints or preferences? (optional): Focus on tools and memory

STUDY PLAN
============================================================
Student: Ateeq
Subject: LangChain
Duration: 5 day(s)
Total hours: 10 hour(s)

Sessions:
  Day 1: LangChain basics (2 hr) - Learn what LangChain is and review key concepts.
  Day 2: Prompts and models (2 hr) - Practice simple prompts and model calls.
  Day 3: Tools (2 hr) - Build and test a custom tool with @tool.
  Day 4: Memory (2 hr) - Add InMemorySaver and test same-thread recall.
  Day 5: Structured output (2 hr) - Build a StudyPlan schema and generate a plan.

Tips:
  1. Take a 5-10 minute break each hour.
  2. Review the previous day's notes before starting.

JSON (structured output):
{
  "student_name": "Ateeq",
  "subject": "LangChain",
  "total_hours": 10.0,
  "duration_days": 5,
  "sessions": [
    {"day": 1, "topic": "LangChain basics", "hours": 2.0, "activity": "Learn what LangChain is and review key concepts."},
    {"day": 2, "topic": "Prompts and models", "hours": 2.0, "activity": "Practice simple prompts and model calls."},
    {"day": 3, "topic": "Tools", "hours": 2.0, "activity": "Build and test a custom tool with @tool."},
    {"day": 4, "topic": "Memory", "hours": 2.0, "activity": "Add InMemorySaver and test same-thread recall."},
    {"day": 5, "topic": "Structured output", "hours": 2.0, "activity": "Build a StudyPlan schema and generate a plan."}
  ],
  "tips": [
    "Take a 5-10 minute break each hour.",
    "Review the previous day's notes before starting."
  ]
}
```

> The exact wording will vary by model, but the structure and facts should match the tool results and schema.

### Q6 — Unknown course (handled gracefully)

```text
You: When is the Data Science class?
Assistant: I don't have schedule data for 'Data Science'. Available courses with sample schedules: Python Programming, LangChain Fundamentals, Generative AI. Please check the official timetable for other courses.
```

### Q7 — Invalid study input (handled gracefully)

```text
You: Estimate study hours for -3 topics.
Assistant: Invalid input: 'topics' must be greater than 0. Please provide a positive number of topics.
```

### Q8 — New thread does not recall old memory

```text
You: /reset
(started a new session with a new thread_id)
You: What is my name?
Assistant: I don't know your name yet. Could you tell me?
```

## Memory note (important)

The CLI and backend use `InMemorySaver`. That means:

- memory is stored only in the current Python process,
- memory is temporary,
- memory is lost when the app restarts,
- memory is not shared across different processes.

On Vercel, a later request may reach a different process and fail to find its
session. Use a persistent Python host if reliable conversation memory is needed.

## Sample data

The tools use small, clearly labeled sample data in `tools.py`:

- Courses: Python, LangChain, Generative AI
- Terms: LLM, token, embedding, RAG, agent, tool calling

Replace these with real course schedules/definitions before real use.

## Optional enhancements (after the core works)

- Add a `quiz_question` tool.
- Stream responses with `agent.stream()`.
- Switch model providers via `MODEL_NAME`.
- Add `SummarizationMiddleware` for longer conversations.

## Troubleshooting

- **`OPENAI_API_KEY is missing`**: set a real key in `.env` or in your environment.
- **Model not found / no access**: change `MODEL_NAME` in `.env` to a model your account supports.
- **Dependency errors**: make sure your virtual environment is activated, then rerun `pip install -r requirements.txt`.
- **Network/provider errors**: check your internet connection and API provider status.
