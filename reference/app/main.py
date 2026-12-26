import asyncio, json, logging
from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from app import agent
from app.models import Goal, Replan

load_dotenv()
app = FastAPI()

def stream(job):
    async def events():
        q: asyncio.Queue = asyncio.Queue()
        async def emit(step, detail):
            await q.put({"step": step, "detail": detail})
        async def work():
            try:
                await q.put({"plan": await asyncio.wait_for(job(emit), 180)})
            except Exception:
                logging.exception("agent failed")
                await q.put({"error": "We couldn't finish your plan. Please retry."})
            await q.put(None)
        task = asyncio.create_task(work())
        try:
            while (item := await q.get()) is not None:
                yield f"data: {json.dumps(item)}\n\n"
        finally:
            task.cancel()
    return StreamingResponse(events(), media_type="text/event-stream")

@app.get("/health")
def health():
    return {"ok": True}

@app.post("/api/plan")
def plan(goal: Goal):
    return stream(lambda emit: agent.run(goal, emit))

@app.post("/api/replan")
def replan(req: Replan):
    async def job(emit):
        n = req.from_week
        extra = (f"Current plan: {json.dumps(req.plan)}\nRevise from week {n} onward. Feedback: {req.feedback}\n"
                 "Return all weeks and list what changed.")
        new = await agent.run(req.goal, emit, extra)
        new["weeks"] = req.plan["weeks"][:n - 1] + new["weeks"][n - 1:]
        return new
    return stream(job)

app.mount("/", StaticFiles(directory="static", html=True))
