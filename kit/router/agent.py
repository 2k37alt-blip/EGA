#!/usr/bin/env python3
import json, os, socket, sqlite3, struct, sys, threading, time, urllib.request

BASE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(BASE, "config.json")) as f:
    CFG = json.load(f)
REGS = [r for r in CFG["registers"] if r["addr"]]

def recv_exact(s, n):
    buf = b""
    while len(buf) < n:
        chunk = s.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("DTI closed connection")
        buf += chunk
    return buf

def read_register(s, tid, addr):
    fc = 4 if addr // 10000 == 3 else 3          # 3xxxx: FC04, 4xxxx: FC03
    offset = addr % 10000 - 1
    s.sendall(struct.pack(">HHHBBHH", tid, 0, 6, CFG["unit_id"], fc, offset, 1))
    rtid, _, length, _ = struct.unpack(">HHHB", recv_exact(s, 7))
    pdu = recv_exact(s, length - 1)
    if rtid != tid or pdu[0] != fc:
        raise IOError("Modbus error at %d: %s" % (addr, pdu.hex()))
    return struct.unpack(">H", pdu[2:4])[0]

def read_sample():
    values = {}
    with socket.create_connection((CFG["dti_ip"], CFG["dti_port"]), timeout=3) as s:
        for tid, r in enumerate(REGS, 1):
            raw = read_register(s, tid, r["addr"])
            if r["signed"] and raw > 32767:
                raw -= 65536
            values[r["name"]] = round(raw * r["scale"], 3)
    return values

def open_db():
    db = sqlite3.connect(os.path.join(BASE, "queue.db"), timeout=10)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE IF NOT EXISTS q(ts INTEGER PRIMARY KEY, body TEXT)")
    return db

def reader():
    db = open_db()
    while True:
        start = time.time()
        sample = {"ts": int(start), "values": {}, "error": None}
        try:
            sample["values"] = read_sample()
        except Exception as e:
            sample["error"] = str(e)[:200]
        try:
            with db:
                db.execute("INSERT OR IGNORE INTO q VALUES(?,?)", (sample["ts"], json.dumps(sample)))
        except sqlite3.Error as e:
            print("queue:", e)
        time.sleep(max(0, CFG["interval"] - (time.time() - start)))

def sender():
    db = open_db()
    delay = 1
    while True:
        try:
            rows = db.execute("SELECT ts, body FROM q ORDER BY ts LIMIT 50").fetchall()
            if rows:
                body = {"device_id": CFG["device_id"], "samples": [json.loads(b) for _, b in rows]}
                req = urllib.request.Request(CFG["server_url"], json.dumps(body).encode(),
                    {"Content-Type": "application/json", "X-API-Key": CFG["api_key"]})
                urllib.request.urlopen(req, timeout=90).close()   # raises on non-2xx
                with db:
                    db.executemany("DELETE FROM q WHERE ts=?", [(t,) for t, _ in rows])
            delay = 1
            if len(rows) < 50:
                time.sleep(CFG["interval"])
        except Exception as e:
            print("send:", e)
            time.sleep(delay)
            delay = min(delay * 2, 60)

if __name__ == "__main__":
    if not REGS:
        sys.exit("No register address in config.json")
    if "--test" in sys.argv:
        print(read_sample())
    else:
        threading.Thread(target=sender, daemon=True).start()
        reader()
