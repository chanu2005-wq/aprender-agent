<<<<<<< HEAD
# aprender-agent
=======
# Aprender
An AI agent that builds and adapts a week-by-week plan from real YouTube videos.

Agent loop: draft roadmap, call search_youtube, choose videos, check weekly hours, revise, stream each step.

## Run
    python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    cp .env.example .env   # add your keys
    uvicorn app.main:app --reload
Open http://localhost:8000

## Deploy
Push to GitHub, then create a Render Blueprint (render.yaml) and add the two keys.

## Limits
YouTube only, no login or database, progress stays in the browser.
>>>>>>> a792ab7 (Aprender: Django learning path agent)
