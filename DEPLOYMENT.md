# Deployment

The FastAPI backend can be deployed on Vercel. The Streamlit interface requires
a persistent Python process and must be hosted separately, for example on
[Streamlit Community Cloud](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy).
Vercel uses the FastAPI entry point in `app.py` and installs dependencies from
`requirements.txt`.

## Backend on Vercel

1. Import this repository as a Vercel project and select the FastAPI framework
   if prompted. Set these environment variables in the Vercel project:
   - `OPENAI_API_KEY`: your provider key.
   - `MODEL_NAME`: a model your account supports, e.g. `openai:gpt-4o-mini`.
   - `BACKEND_API_KEY`: a long, randomly generated secret shared only with the
     Streamlit server. For example, generate one locally with
     `python -c "import secrets; print(secrets.token_urlsafe(32))"`.
2. Deploy and record the HTTPS deployment address. The backend requires the
   shared key on all routes and refuses Vercel requests if it is not configured.
   Its request limit is per process and does not protect across instances.

The backend stores sessions in memory. Vercel can send consecutive requests to
different instances, so a chat may fail with an expired session or lose its
history even immediately after it starts. Instances and their memory can also
be discarded at any time. A persistent Python host is needed for reliable
in-memory conversations; multiple workers would still have separate memory.

## Streamlit UI

1. Deploy `streamlit_app.py` on a host that runs Streamlit.
2. Set `BACKEND_URL` to the backend's HTTPS address and `BACKEND_API_KEY` to the
   same secret configured on Vercel, using the Streamlit host's secrets manager.
   Keep `OPENAI_API_KEY` only on the backend.
3. Open the UI, ask a question, create a study plan, and verify that a new
   conversation starts with fresh memory.

Never commit real keys. The guardrails reduce some common
instruction-injection attempts but cannot guarantee detection of every unsafe
or indirect request. A live Vercel deployment has not been verified in this workspace.
