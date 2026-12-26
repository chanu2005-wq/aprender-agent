# Aprender

Aprender generates personalized, week-by-week learning paths using Django, Gemini and YouTube. Learners can track tasks locally and request changes from a selected week onward.

## Architecture

- Django serves the HTML template and API through ASGI with Uvicorn.
- Plain JavaScript consumes server-sent events from `POST /api/plan` and `POST /api/replan`.
- Gemini drafts a roadmap and selects video IDs from YouTube search results. The planner limits searches and allocates video time within the weekly budget.
- Progress and the current plan are stored in browser localStorage. There is no database or login. Clearing browser storage removes the saved plan.
- `GET /health` returns the application health response. It does not check external APIs.

## Local setup

From the repository root, using a Python virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` if you use a local environment file. Supply your own `GEMINI_API_KEY` and `YOUTUBE_API_KEY`. Set `GEMINI_MODEL` to override the default `gemini-3.5-flash-lite`. Do not commit your local environment file.

```bash
uvicorn config.asgi:application --host 127.0.0.1 --port 8000 --reload
```

Open http://127.0.0.1:8000. Generation and replanning require API access and are subject to provider quotas.

## Checks

```bash
python manage.py check
python manage.py test planner
node --check static/js/app.js
```

The automated planner tests mock external integrations. A passing test suite does not establish live API availability.

## Render

`render.yaml` defines a Python web service with these commands.

- Build: `pip install -r requirements.txt && python manage.py collectstatic --noinput`
- Start: `uvicorn config.asgi:application --host 0.0.0.0 --port $PORT`
- Health check: `/health`

The Blueprint lists `GEMINI_API_KEY`, `YOUTUBE_API_KEY` and `GEMINI_MODEL`. Supply API values through Render's Environment settings. Review the Django production configuration for the service before deployment. After an authorized deployment, verify the homepage, health endpoint and static JavaScript, then verify one plan and replan with permission.

Deployment and live API success are not established by this configuration alone.
