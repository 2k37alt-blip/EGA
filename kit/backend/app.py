import hmac, json, os, urllib.request
from typing import Dict, List, Optional
from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

DB_URL = os.environ["TURSO_URL"].replace("libsql://", "https://").rstrip("/") + "/v2/pipeline"
DB_TOKEN = os.environ["TURSO_TOKEN"]
API_KEY = os.environ["API_KEY"]      # router: write
READ_KEY = os.environ["READ_KEY"]    # engineer: read

def arg(v):
    if v is None:
        return {"type": "null"}
    if isinstance(v, int):
        return {"type": "integer", "value": str(v)}
    return {"type": "text", "value": v}

def sql(query, args=()):
    body = {"requests": [{"type": "execute", "stmt": {"sql": query, "args": [arg(a) for a in args]}},
                         {"type": "close"}]}
    req = urllib.request.Request(DB_URL, json.dumps(body).encode(),
        {"Authorization": "Bearer " + DB_TOKEN, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as r:
        res = json.load(r)["results"][0]
    if res["type"] != "ok":
        raise RuntimeError(res["error"]["message"])
    out = res["response"]["result"]
    cols = [c["name"] for c in out["cols"]]
    return [dict(zip(cols, [c.get("value") for c in row])) for row in out["rows"]]

sql("CREATE TABLE IF NOT EXISTS samples(device_id TEXT, ts INTEGER, data TEXT, error TEXT, "
    "PRIMARY KEY(device_id, ts)) WITHOUT ROWID")

class Sample(BaseModel):
    ts: int
    values: Dict[str, float]
    error: Optional[str] = None

class Batch(BaseModel):
    device_id: str
    samples: List[Sample] = Field(min_length=1, max_length=50)

app = FastAPI()

def check(given, expected):
    if not hmac.compare_digest(given.encode(), expected.encode()):
        raise HTTPException(401, "bad key")

def unpack(row):
    return {"ts": int(row["ts"]), "values": json.loads(row["data"]), "error": row["error"]}

@app.post("/api/ingest")
def ingest(batch: Batch, x_api_key: str = Header()):
    check(x_api_key, API_KEY)
    args = []
    for s in batch.samples:
        args += [batch.device_id, s.ts, json.dumps(s.values), s.error]
    marks = ",".join(["(?,?,?,?)"] * len(batch.samples))
    sql("INSERT OR IGNORE INTO samples VALUES " + marks, args)
    return {"ok": len(batch.samples)}

@app.get("/api/latest")
def latest(device_id: str, x_api_key: str = Header()):
    check(x_api_key, READ_KEY)
    rows = sql("SELECT ts, data, error FROM samples WHERE device_id=? ORDER BY ts DESC LIMIT 1", [device_id])
    return unpack(rows[0]) if rows else None

@app.get("/api/history")
def history(device_id: str, start: int, end: int, x_api_key: str = Header()):
    check(x_api_key, READ_KEY)
    rows = sql("SELECT ts, data, error FROM samples WHERE device_id=? AND ts BETWEEN ? AND ? "
               "ORDER BY ts LIMIT 5000", [device_id, start, end])
    return [unpack(r) for r in rows]

from fastapi.responses import FileResponse

@app.get("/")
def home():
    return FileResponse(os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html"))
