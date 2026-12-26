# Aprender

Aprender is a personalized learning-path generator. Its [live site](https://aprender-agent.onrender.com) is provided for convenience; availability has not been verified here.

## Problem

Finding a sensible order for learning a skill takes time. Learners also need to fit resources and practice into the hours they have each week.

## Solution

Aprender accepts a skill, experience level, weekly hours, duration and learning style. It generates a week-by-week roadmap with tasks, practice suggestions and YouTube video links. Learners can mark tasks complete and request a revision from a selected week onward.

## Agent flow

```mermaid
flowchart TD
    A[Learner submits a goal] --> B[Django validates the request]
    B --> C[Gemini drafts weeks and search queries]
    C --> D[YouTube search and video details]
    D --> E[Filter videos by weekly time budget]
    E --> F[Gemini selects video IDs]
    F --> G[Resolve IDs and enforce video-time budget]
    G --> H[Stream completed plan to browser]
    H --> I[Render weeks and save progress locally]
    I --> J[Request replan from a selected week]
    J --> C
    J -. Earlier weeks retained .-> H
```

The server streams progress events and the final result from `POST /api/plan` or `POST /api/replan`. The planner limits YouTube searches to six per run and can make one additional search and selection attempt within that limit. Replanning generates the selected week and later weeks while retaining the earlier weeks.

## Tech stack

- **Backend:** Python, Django, Pydantic
- **Serving:** Uvicorn, ASGI, WhiteNoise
- **Frontend:** Django templates, plain JavaScript, Tailwind CSS via CDN
- **Integrations:** Google Gemini through `google-genai`, YouTube Data API
- **Streaming:** Server-sent events consumed through Fetch
- **Persistence:** Browser `localStorage`
- **Deployment configuration:** Render Blueprint in `render.yaml`

## Local setup

From the repository root, create and activate a virtual environment and install the dependencies.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

Provide the environment variables listed below in your local environment or in a local `.env` file. The application loads `.env` when present. You can use `.env.example` as a starting point. Do not commit your local environment file.

Start the ASGI application from the repository root.

```bash
uvicorn config.asgi:application --host 127.0.0.1 --port 8000 --reload
```

Open http://127.0.0.1:8000. Generating and replanning require access to the Gemini and YouTube APIs.

## Environment variables

| Name | Purpose |
| --- | --- |
| `SECRET_KEY` | Required Django application setting. |
| `DEBUG` | Django debug setting. |
| `ALLOWED_HOSTS` | Comma-separated host list. |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated trusted origins. |
| `GEMINI_API_KEY` | Gemini API access. |
| `YOUTUBE_API_KEY` | YouTube Data API access. |
| `GEMINI_MODEL` | Optional model override; the code defaults to `gemini-3.5-flash-lite`. |
| `DAILY_PLAN_LIMIT` | Optional daily request limit; defaults to 100. |

## Render

`render.yaml` defines a Python web service. Its build command installs dependencies and collects static files. Its start command runs Uvicorn with `config.asgi:application` and Render's port. The health check uses `/health`.

The Blueprint declares the application environment variables. Supply the service-specific values in Render's environment configuration. The health endpoint reports application health and does not verify external API access.

## Limitations

- Live API availability, latency and quotas depend on the configured providers. The planner may return a week without videos when no suitable results are selected.
- Resource selection is limited to YouTube videos. Concept-focused and project-based preferences guide video selection; the app does not retrieve separate reading materials or interactive exercises.
- The time budget checks video duration; task and practice durations are not independently measured.
- Plans and progress are stored in the current browser. There is no account, database or cross-device synchronization. Clearing browser storage removes the saved plan.
- Request limits and search caching are process-local and do not provide shared state across service instances.
- Automated tests use mocked external integrations. They do not establish that live generation or deployment succeeds.
