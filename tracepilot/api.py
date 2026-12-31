"""One ASGI worker, a bounded task queue and durable SQLite checkpoints."""

import asyncio
import json
import os
import shutil
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Literal
from uuid import uuid4

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from . import harness, policy, repair, tools


class Job(BaseModel):
    model_config = ConfigDict(extra="forbid")
    case: Literal["note", "fee", "total"]
    model: Literal["rules", "api", "local", "tuned"] = "rules"
    attempts: int = Field(2, ge=1, le=4)
    budget: int = Field(64000, ge=1000, le=160000)
    control: bool = False


class Store:
    def __init__(self, path):
        path.parent.mkdir(exist_ok=True, parents=True)
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, body TEXT NOT NULL)")
            db.execute("""UPDATE jobs SET body=json_set(body,'$.status','paused')
                        WHERE json_extract(body,'$.status')='running'""")

    def save(self, s):
        s["updated"] = time.time()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute(
                "INSERT INTO jobs VALUES (?,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
                (s["id"], json.dumps(s)),
            )

    def get(self, key):
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute("SELECT body FROM jobs WHERE id=?", (key,)).fetchone()
        if not row:
            raise HTTPException(404, "unknown_job")
        return json.loads(row[0])

    def recent(self):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("SELECT body FROM jobs ORDER BY rowid DESC LIMIT 100").fetchall()
        return [json.loads(r[0]) for r in rows]


def create(path=None):
    lock = threading.Lock()
    signals = {}

    @asynccontextmanager
    async def lifespan(app):
        nonlocal store, pool
        store = Store(Path(path or os.getenv("TRACEPILOT_DB", ".runtime/incidents.sqlite3")))
        pool = ThreadPoolExecutor(max_workers=2)
        yield
        for stop in list(signals.values()):
            stop.set()
        pool.shutdown()

    store = pool = None
    app = FastAPI(title="TracePilot", version="0.2.0", lifespan=lifespan)

    @app.middleware("http")
    async def boundary(req: Request, call_next):
        origin = req.headers.get("origin")
        if req.method == "POST" and origin and origin != str(req.base_url).rstrip("/"):
            return Response(status_code=403)
        response = await call_next(req)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        return response

    def submit(s):
        if len(signals) >= 6 or s["id"] in signals:
            raise HTTPException(409, "busy")
        stop = threading.Event()
        signals[s["id"]] = stop
        s["status"] = "running"
        store.save(s)

        def worker():
            try:
                harness.run(s, store.save, stop.is_set)
            except Exception:
                s["status"] = "failed"
                store.save(s)
            finally:
                with lock:
                    signals.pop(s["id"], None)

        pool.submit(worker)
        return {"id": s["id"]}

    @app.get("/api/health")
    def health():
        try:
            ready = httpx.get(tools.LAB_URL + "/actuator/health", timeout=2, trust_env=False).is_success
        except httpx.HTTPError:
            ready = False
        return {
            "orders": ready,
            "runner": repair.JUNIT.exists()
            and all(shutil.which(c) is not None for c in ["java", "javac", "git"]),
            "models": [m for m in policy.PROFILES if policy.available(m)],
            "transport": os.getenv("TOOL_TRANSPORT", "http"),
        }

    @app.post("/api/jobs", status_code=202)
    def start(job: Job):
        if (
            (job.model == "rules" and job.attempts > 2)
            or not policy.available(job.model)
            or (job.control and job.model != "rules")
        ):
            raise HTTPException(409, "invalid_profile")
        with lock:
            return submit(
                dict(
                    job.model_dump(),
                    version="0.2.0",
                    id=uuid4().hex,
                    created=time.time(),
                    events=[],
                    next="plan",
                    reserved=0,
                    tried=[],
                    checks=[],
                )
            )

    @app.get("/api/jobs")
    def recent():
        return store.recent()

    @app.get("/api/jobs/{key}")
    def detail(key: str):
        return store.get(key)

    @app.get("/api/jobs/{key}/stream")
    async def stream(key: str):
        store.get(key)

        async def frames():
            last = None
            while True:
                s = await asyncio.to_thread(store.get, key)
                if last != s["updated"]:
                    yield "data: " + json.dumps(s) + "\n\n"
                    last = s["updated"]
                if s["status"] != "running":
                    break
                await asyncio.sleep(0.35)

        return StreamingResponse(
            frames(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/jobs/{key}/{action}")
    def transition(key: str, action: Literal["pause", "resume", "approve", "reject"]):
        with lock:
            s = store.get(key)
            if action == "pause" and s["status"] == "running" and key in signals:
                signals[key].set()
            elif action == "resume" and s["status"] == "paused":
                if s["model"] != "rules" and (not s.get("version") or not policy.available(s["model"])):
                    raise HTTPException(409, "restart_with_new_profile")
                return submit(s)
            elif action in ("approve", "reject") and s["status"] == "pending":
                s["status"] = "approved" if action == "approve" else "rejected"
                store.save(s)
            else:
                raise HTTPException(409, "invalid_transition")
        return {"id": key}

    @app.get("/api/jobs/{key}/patch")
    def patch(key: str):
        s = store.get(key)
        if s["status"] != "approved":
            raise HTTPException(409, "approval_required")
        return Response(
            s["patch"],
            media_type="text/x-diff",
            headers={"Content-Disposition": f'attachment; filename="{key}.patch"'},
        )

    web = repair.ROOT / "frontend/dist"
    if web.is_dir():
        app.mount("/", StaticFiles(directory=web, html=True))
    return app


app = create()
