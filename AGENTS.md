# Aprender: instructions for the coding agent

## Goal
An AI agent that builds and adapts a week-by-week learning plan from free resources.
Inputs: skill, level (Beginner/Intermediate/Advanced), hours per week (2-40),
weeks (4/8/12), style (Video/Reading/Hands-on/Mixed).
Hackathon needs: public GitHub repo, working live link, demo video up to 3 minutes,
and visible AI agent behaviour. Deadline: 27 Dec 2026, about 8:00 PM IST (confirm on Unstop).

## Fixed stack
- Python + Django for all backend code and page serving. No FastAPI, Next.js or TypeScript.
- Plain JavaScript for the browser only. HTML in Django templates, Tailwind from CDN.
- Gemini via google-genai with tool calling. Model from GEMINI_MODEL (default gemini-3.8-flash).
- YouTube Data API v3. Progress in localStorage. No database, login or admin.
- Deploy: one Render web service, run with ASGI (uvicorn), static files via WhiteNoise.

## Folder structure
    manage.py
    config/          settings.py, urls.py, asgi.py
    planner/         apps.py, urls.py, views.py, agent.py, schemas.py, tools/youtube.py, tests/
    templates/       index.html
    static/js/       app.js, tailwind.config.js
    requirements.txt, render.yaml, .env.example, .gitignore, README.md
    reference/       old code, read only, never imported or deployed

## Behaviour
1. POST /api/plan streams real agent steps as server-sent events, then the plan.
2. The agent drafts a roadmap, calls search_youtube, picks videos, checks weekly hours, revises.
3. POST /api/replan changes only the selected week onward.
4. GET /health returns ok.

## Problems in the reference code that must not be carried over
1. Resource links: if the model returns its own "resources", they are accepted, so a link
   can be invented or unsafe. Accept only URLs from the search tool. On replan, validate
   the old plan from the browser and allow only https://www.youtube.com/watch links.
2. The model's JSON is not validated (week count, missing fields, types).
3. The hour check trusts the model's own number. Also count the chosen video minutes.
4. A search with no results is not handled cleanly.
5. There is no rate limit, so anyone can use up the API quota.
6. "Start over" deletes the plan without asking.
7. The code has only had a syntax check. It has never run against the real APIs.

## Rules
- Do one step at a time. Run it, show the output, then stop and wait.
- Never say something works unless you ran it. Say what you could not test.
- Never print, commit or hard-code keys. Never invent URLs.
- Check current official docs for library usage and versions before coding.

## Prompts (send one at a time)

### P0
    Read AGENTS.md and everything in reference/. Do not write code. Give me your plan,
    the files you will create and anything unclear.

### P1
    Create the Django skeleton with /health and the index page. No database. Run
    python manage.py check, start it with uvicorn and show that both URLs respond.

### P2
    Port the YouTube tool, schemas and agent into planner/, fixing problems 1-4.
    Add tests with mocked Gemini and YouTube, and run them.

### P3
    Add /api/plan and /api/replan as async views with streaming responses under ASGI.
    Handle CSRF from fetch, errors, timeout and a per-IP rate limit. Test the stream.

### P4
    Port the page and JavaScript into templates/ and static/, using my design in
    reference/stitch/ if present. Fix problem 6. Keep text insertion safe (textContent).

### P5
    Run one real plan and one replan with my .env keys. Fix each error at its root
    cause and repeat until both succeed.

### P6
    Prepare Render: SECRET_KEY, DEBUG off, ALLOWED_HOSTS, CSRF trusted origins,
    collectstatic, WhiteNoise, render.yaml. Then guide me through GitHub and deployment
    and test the live link.

### P7
    Write README.md from the actual code and a demo script under 3 minutes.
