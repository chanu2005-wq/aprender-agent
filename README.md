<div align="center">

<img src="templates/Banner.svg" alt="Aprender: a week-by-week learning path that fits your hours" width="100%">

<br>

![Python](https://img.shields.io/badge/Python-17153B?style=for-the-badge&logo=python&logoColor=5EEAD4)
![Django](https://img.shields.io/badge/Django-17153B?style=for-the-badge&logo=django&logoColor=5EEAD4)
![JavaScript](https://img.shields.io/badge/JavaScript-17153B?style=for-the-badge&logo=javascript&logoColor=5EEAD4)
![Gemini](https://img.shields.io/badge/Gemini-17153B?style=for-the-badge&logo=googlegemini&logoColor=5EEAD4)
![YouTube](https://img.shields.io/badge/YouTube_API-17153B?style=for-the-badge&logo=youtube&logoColor=5EEAD4)

### [Open the live site](https://aprender-agent.onrender.com)

<sub>Provided for convenience. Availability has not been verified here.</sub>

[Features](#what-you-get) · [Agent flow](#how-the-agent-works) · [Tech stack](#tech-stack) · [Run locally](#run-it-locally) · [Limitations](#limitations)

</div>

<!-- Add your demo video link here -->

## Why Aprender

Finding a sensible order for learning a skill takes time. Learners also need to fit resources and practice into the hours they have each week.

## What you get

Tell Aprender your **skill, experience level, weekly hours, duration and learning style**.

<table>
<tr>
<td width="50%" valign="top">

### 🗺️ A weekly roadmap
Tasks and practice suggestions, organized week by week.

</td>
<td width="50%" valign="top">

### ▶️ Video resources
YouTube links filtered against your weekly time budget.

</td>
</tr>
<tr>
<td width="50%" valign="top">

### ✅ Progress tracking
Mark tasks complete. Progress is saved in your browser.

</td>
<td width="50%" valign="top">

### 🔁 Replanning
Revise from any selected week while earlier weeks stay.

</td>
</tr>
</table>

## How the agent works

```mermaid
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#17153B','primaryTextColor':'#ffffff','primaryBorderColor':'#5EEAD4','lineColor':'#8B87D9'}}}%%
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

| Behavior | Detail |
| --- | --- |
| **Streaming** | Progress events and the final result come from `POST /api/plan` or `POST /api/replan`. |
| **Search limit** | Up to six YouTube searches per run, including one possible extra search and selection attempt. |
| **Replanning** | Regenerates the selected week and later ones. Earlier weeks are retained. |

## Tech stack

| Layer | Tools |
| --- | --- |
| **Backend** | Python, Django, Pydantic |
| **Serving** | Uvicorn, ASGI, WhiteNoise |
| **Frontend** | Django templates, plain JavaScript, Tailwind CSS via CDN |
| **Integrations** | Google Gemini through `google-genai`, YouTube Data API |
| **Streaming** | Server-sent events consumed through Fetch |
| **Persistence** | Browser `localStorage` |
| **Deployment** | Render Blueprint in `render.yaml` |

## Run it locally

**1. Install** (from the repository root)

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

**2. Configure.** Set the variables below in your environment or in a local `.env` file, which the app loads when present. Start from `.env.example`.

> [!WARNING]
> Do not commit your local environment file.

<details>
<summary><b>Environment variables</b></summary>

| Name | Purpose |
| --- | --- |
| `SECRET_KEY` | Required Django application setting. |
| `DEBUG` | Django debug setting. |
| `ALLOWED_HOSTS` | Comma-separated host list. |
| `CSRF_TRUSTED_ORIGINS` | Comma-separated trusted origins. |
| `GEMINI_API_KEY` | Gemini API access. |
| `YOUTUBE_API_KEY` | YouTube Data API access. |
| `GEMINI_MODEL` | Optional model override; defaults to `gemini-3.5-flash-lite`. |
| `DAILY_PLAN_LIMIT` | Optional daily request limit; defaults to 100. |

</details>

**3. Start**

```bash
uvicorn config.asgi:application --host 127.0.0.1 --port 8000 --reload
```

Open http://127.0.0.1:8000. Generating and replanning require access to the Gemini and YouTube APIs.

## Deploy on Render

`render.yaml` defines a Python web service:

- The build command installs dependencies and collects static files.
- The start command runs Uvicorn with `config.asgi:application` and Render's port.
- The health check uses `/health`. It reports application health and does not verify external API access.

The Blueprint declares the application environment variables. Supply the service-specific values in Render's environment configuration.

## Limitations

> [!NOTE]
> Live API availability, latency and quotas depend on the configured providers.

- A week may have no videos when no suitable results are selected.
- Resources are limited to YouTube videos. Concept-focused and project-based preferences guide video selection; no separate reading materials or interactive exercises are retrieved.
- The time budget checks video duration. Task and practice durations are not independently measured.
- Plans and progress stay in the current browser. There is no account, database or cross-device sync, and clearing browser storage removes the saved plan.
- Request limits and search caching are process-local, so they are not shared across service instances.
- Automated tests use mocked external integrations. They do not establish that live generation or deployment succeeds.
