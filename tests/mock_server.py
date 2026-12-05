"""Local deterministic HTTP replay, only started by the mock Compose overlay."""

import json
from datetime import datetime, timedelta, timezone

import exchange_calendars as calendars
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.data import read_csv
from tests.test_data import bar

app = FastAPI()
history = read_csv("/data/nvda.csv")
calendar = calendars.get_calendar("XNYS")
dates = calendar.sessions_in_range(history[-1]["date"], "2027-01-01").strftime("%Y-%m-%d")
stages = ["WAITING", "OPEN", "OPEN", "CLOSED", "FINISHED"]
index = 0
released = {}
receipts = {"predictions": {}, "agent-events": {}}
deadline = None


def now():
    return datetime.now(timezone.utc)


def authorize(request):
    return request.headers.get("authorization") == "Bearer local-fixture"


@app.post("/fixture/stage/{stage}")
def set_stage(stage: int):
    global index, deadline
    if not 0 <= stage < len(stages):
        return JSONResponse({}, status_code=422)
    index = stage
    deadline = (now() + timedelta(seconds=90)).isoformat()
    if stage in (1, 2, 3):
        released[f"test-{min(stage, 2)}"] = deadline
    return {"stage": index}


def session():
    if index == 0:
        as_of = event = target = None
    elif index == 4:
        as_of, event, target = dates[2], None, None
    else:
        i = min(index, 2)
        as_of, event, target = dates[i - 1], f"test-{i}", dates[i]
    return {"schema_version": "1.0", "session_id": "local-fixture", "mode": "REPLAY", "symbol": "NVDA",
            "event_id": event, "as_of": as_of, "next_session": target, "poll_seconds": 1,
            "phase": stages[index], "deadline_utc": deadline if 0 < index < 4 else None,
            "evidence_deadline_utc": (now() + timedelta(minutes=10)).isoformat()}


@app.get("/v1/session")
def get_session(request: Request):
    return session() if authorize(request) else JSONResponse({"error_code": "AUTH", "message": "unauthorized"}, 401)


@app.get("/v1/bars")
def get_bars(request: Request, limit: int = 750):
    if not authorize(request):
        return JSONResponse({}, 401)
    state = session()
    bars = history.copy()
    for i in range(1, 3 if index == 4 else 2 if index >= 2 else 1):
        value = history[-1]["close"] + i
        bars.append(bar(dates[i]) | {"open": value, "high": value + 1, "low": value - 1,
                                  "close": None if i == 1 and index in (2, 3) else value, "volume": 2_000_000})
    return {**{key: state[key] for key in ("session_id", "event_id", "as_of")}, "bars": bars[-limit:]}


@app.post("/v1/{kind}")
async def accept(kind, request: Request):
    if not authorize(request):
        return JSONResponse({}, 401)
    if kind not in receipts:
        return JSONResponse({}, 404)
    raw = await request.body()
    payload = json.loads(raw)
    key = payload["event_id" if kind == "predictions" else "evidence_id"]
    if payload["session_id"] != "local-fixture":
        return JSONResponse({"error_code": "IDENTITY", "message": "wrong session"}, 403)
    previous = receipts[kind].get(key)
    if previous:
        return JSONResponse(previous[1], 200) if previous[0] == raw else JSONResponse({}, 409)
    if kind == "predictions" and (key != session()["event_id"] or stages[index] != "OPEN" or
                                  now() >= datetime.fromisoformat(released[key])):
        return JSONResponse({}, 409)
    receipt = {"receipt_id": f"fixture-{key}", "accepted_at": now().isoformat(), "status": "ACCEPTED"}
    receipts[kind][key] = (raw, receipt)
    return JSONResponse(receipt, 201)


@app.get("/fixture/receipts")
def get_receipts():
    return {kind: [json.loads(raw) for raw, _ in values.values()] for kind, values in receipts.items()}
