import os, time, sqlite3, threading, uuid, requests, base64, json
from datetime import datetime, timezone
from contextlib import closing
from fastapi import FastAPI, HTTPException, Depends
from fastapi.security import HTTPBasic, HTTPBasicCredentials
import secrets
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi import Depends
import secrets
from pywebpush import webpush, WebPushException
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization
from fastapi.staticfiles import StaticFiles

APP_NAME = "BTC Smart Trader 1.0"
DB_PATH = os.getenv("DB_PATH", "/data/btc_trader.db")
BINANCE_BASE = "https://testnet.binance.vision"
SYMBOL = "BTCUSDT"
INTERVAL = "1h"
QUOTE_PER_TRADE = float(os.getenv("PAPER_TRADE_USDT", "50"))
INITIAL_USDT = float(os.getenv("PAPER_INITIAL_USDT", "1000"))

app = FastAPI(title=APP_NAME)
security = HTTPBasic()

def require_auth(credentials: HTTPBasicCredentials = Depends(security)):
    user = os.getenv("DASHBOARD_USER", "")
    password = os.getenv("DASHBOARD_PASSWORD", "")
    if not user or not password:
        raise HTTPException(503, "Chưa cấu hình DASHBOARD_USER và DASHBOARD_PASSWORD.")
    if not (secrets.compare_digest(credentials.username, user) and secrets.compare_digest(credentials.password, password)):
        raise HTTPException(401, "Sai thông tin đăng nhập.", headers={"WWW-Authenticate":"Basic"})
    return credentials.username
security = HTTPBasic()

def require_auth(credentials: HTTPBasicCredentials = Depends(security)):
    expected_user = os.getenv("DASHBOARD_USER", "")
    expected_password = os.getenv("DASHBOARD_PASSWORD", "")
    if not expected_user or not expected_password:
        raise HTTPException(status_code=503, detail="Chưa cấu hình DASHBOARD_USER và DASHBOARD_PASSWORD trên máy chủ.")
    ok_user = secrets.compare_digest(credentials.username, expected_user)
    ok_pass = secrets.compare_digest(credentials.password, expected_password)
    if not (ok_user and ok_pass):
        raise HTTPException(status_code=401, detail="Sai thông tin đăng nhập.",
                            headers={"WWW-Authenticate": "Basic"})
    return credentials.username
app.mount("/static", StaticFiles(directory="static"), name="static")

def db():
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with closing(db()) as c:
        c.execute("""CREATE TABLE IF NOT EXISTS wallet (
            id INTEGER PRIMARY KEY CHECK(id=1), usdt REAL NOT NULL, btc REAL NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS trades (
            id TEXT PRIMARY KEY, time TEXT, side TEXT, price REAL, qty REAL,
            usdt_after REAL, btc_after REAL, note TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS app_state (
            key TEXT PRIMARY KEY, value TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS push_subscriptions (
            endpoint TEXT PRIMARY KEY, subscription_json TEXT NOT NULL, created_at TEXT)""")
        c.execute("INSERT OR IGNORE INTO wallet(id, usdt, btc) VALUES(1, ?, 0)", (INITIAL_USDT,))
        c.commit()

def b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")

def ensure_vapid_keys():
    with closing(db()) as c:
        rows = dict(c.execute("SELECT key,value FROM app_state WHERE key IN ('vapid_private','vapid_public')").fetchall())
        if "vapid_private" in rows and "vapid_public" in rows:
            return rows["vapid_private"], rows["vapid_public"]
        key = ec.generate_private_key(ec.SECP256R1())
        private_raw = key.private_numbers().private_value.to_bytes(32, "big")
        public_raw = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
        private_b64, public_b64 = b64url(private_raw), b64url(public_raw)
        c.execute("INSERT OR REPLACE INTO app_state(key,value) VALUES('vapid_private',?)",(private_b64,))
        c.execute("INSERT OR REPLACE INTO app_state(key,value) VALUES('vapid_public',?)",(public_b64,))
        c.commit()
        return private_b64, public_b64

def send_push(message, title="BTC Smart Trader"):
    private_key, _ = ensure_vapid_keys()
    with closing(db()) as c:
        subs = c.execute("SELECT endpoint,subscription_json FROM push_subscriptions").fetchall()
    for row in subs:
        try:
            webpush(subscription_info=json.loads(row["subscription_json"]), data=json.dumps({
                "title": title, "body": message, "url": "/"
            }), vapid_private_key=private_key, vapid_claims={"sub":"mailto:push@example.com"})
        except WebPushException as exc:
            status = getattr(getattr(exc, "response", None), "status_code", None)
            if status in (404,410):
                with closing(db()) as c:
                    c.execute("DELETE FROM push_subscriptions WHERE endpoint=?",(row["endpoint"],))
                    c.commit()
        except Exception:
            pass

def get_klines():
    r = requests.get(
        f"{BINANCE_BASE}/api/v3/klines",
        params={"symbol": SYMBOL, "interval": INTERVAL, "limit": 100},
        timeout=12
    )
    r.raise_for_status()
    rows = r.json()
    # Bỏ nến cuối đang chạy để tránh tín hiệu thay đổi trước khi nến đóng.
    rows = rows[:-1]
    return [{"time": x[0], "close": float(x[4])} for x in rows]

def ema(values, period):
    k = 2 / (period + 1)
    result = [values[0]]
    for v in values[1:]:
        result.append(v * k + result[-1] * (1-k))
    return result

def rsi(values, period=14):
    if len(values) <= period:
        return 50.0
    gains, losses = [], []
    for i in range(1, len(values)):
        d = values[i] - values[i-1]
        gains.append(max(d, 0))
        losses.append(max(-d, 0))
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period
    for i in range(period, len(gains)):
        avg_gain = (avg_gain*(period-1) + gains[i]) / period
        avg_loss = (avg_loss*(period-1) + losses[i]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

def analyze():
    candles = get_klines()
    closes = [x["close"] for x in candles]
    e9, e21 = ema(closes, 9), ema(closes, 21)
    rv = rsi(closes)
    side, reason = "WAIT", "Chưa có giao cắt EMA xác nhận."
    if len(closes) >= 25:
        if e9[-2] <= e21[-2] and e9[-1] > e21[-1] and 45 <= rv <= 70:
            side, reason = "BUY", "EMA9 vừa cắt lên EMA21; RSI nằm trong vùng lọc 45–70."
        elif e9[-2] >= e21[-2] and e9[-1] < e21[-1] and rv >= 30:
            side, reason = "SELL", "EMA9 vừa cắt xuống EMA21; kiểm tra vị thế trước khi bán."
    return {
        "symbol": SYMBOL, "interval": INTERVAL, "price": closes[-1],
        "ema9": e9[-1], "ema21": e21[-1], "rsi": rv,
        "signal": side, "reason": reason,
        "candle_time": candles[-1]["time"]
    }

def wallet():
    with closing(db()) as c:
        row = c.execute("SELECT usdt, btc FROM wallet WHERE id=1").fetchone()
        return {"usdt": row["usdt"], "btc": row["btc"]}

def trades():
    with closing(db()) as c:
        rows = c.execute("SELECT * FROM trades ORDER BY time DESC LIMIT 30").fetchall()
        return [dict(x) for x in rows]

def maybe_notify_signal(data):
    if data["signal"] not in ("BUY", "SELL"):
        return
    key = f'{data["signal"]}:{data["candle_time"]}'
    with closing(db()) as c:
        old = c.execute("SELECT value FROM app_state WHERE key='last_signal'").fetchone()
        if old and old["value"] == key:
            return
        c.execute("INSERT OR REPLACE INTO app_state(key,value) VALUES('last_signal',?)", (key,))
        c.commit()
    send_push(
        f'Tín hiệu {data["signal"]} BTC/USDT · {data["price"]:,.2f} USDT. RSI {data["rsi"]:.1f}. Mở ứng dụng để xem xét. Đây chưa phải lệnh giao dịch.'
    )

@app.on_event("startup")
def startup():
    init_db()
    def monitor():
        while True:
            try:
                data = analyze()
                maybe_notify_signal(data)
            except Exception:
                pass
            time.sleep(60)
    threading.Thread(target=monitor, daemon=True).start()

@app.get("/", response_class=HTMLResponse, dependencies=[Depends(require_auth)])
def home():
    with open("static/index.html", "r", encoding="utf-8") as f:
        return f.read()


@app.get("/manifest.webmanifest")
def manifest():
    return FileResponse("static/manifest.webmanifest", media_type="application/manifest+json")

@app.get("/sw.js")
def service_worker():
    return FileResponse("static/sw.js", media_type="application/javascript",
                        headers={"Service-Worker-Allowed": "/"})

@app.get("/api/push/public-key", dependencies=[Depends(require_auth)])
def push_public_key():
    _, public_key = ensure_vapid_keys()
    return {"publicKey": public_key}

@app.post("/api/push/subscribe", dependencies=[Depends(require_auth)])
def push_subscribe(payload: dict):
    endpoint = payload.get("endpoint")
    if not endpoint or not isinstance(payload.get("keys"), dict):
        raise HTTPException(400, "Thông tin đăng ký thông báo không hợp lệ.")
    with closing(db()) as c:
        c.execute("INSERT OR REPLACE INTO push_subscriptions(endpoint,subscription_json,created_at) VALUES(?,?,?)",
                  (endpoint, json.dumps(payload), datetime.now(timezone.utc).isoformat()))
        c.commit()
    return {"ok": True, "message": "Đã bật thông báo trên điện thoại."}

@app.get("/health")
def health():
    return {"ok": True, "app": APP_NAME, "mode": "PAPER_ONLY"}

@app.get("/api/dashboard", dependencies=[Depends(require_auth)])
def dashboard():
    try:
        market = analyze()
    except Exception as e:
        raise HTTPException(502, f"Không lấy được dữ liệu Binance Testnet: {str(e)[:180]}")
    maybe_notify_signal(market)
    w = wallet()
    return {"market": market, "wallet": w, "trades": trades(),
            "mode": "PAPER_ONLY"}

@app.post("/api/approve/{side}", dependencies=[Depends(require_auth)])
def approve(side: str):
    side = side.upper()
    if side not in ("BUY", "SELL"):
        raise HTTPException(400, "Chỉ hỗ trợ BUY hoặc SELL")
    try:
        market = analyze()
    except Exception as e:
        raise HTTPException(502, f"Không lấy được giá: {str(e)[:180]}")
    # Paper-only safety: this app never submits any order to Binance.
    if market["signal"] != side:
        raise HTTPException(409, f"Tín hiệu hiện tại là {market['signal']}; không duyệt lệnh {side}.")
    with closing(db()) as c:
        c.execute("BEGIN IMMEDIATE")
        w = c.execute("SELECT usdt, btc FROM wallet WHERE id=1").fetchone()
        usdt, btc, price = float(w["usdt"]), float(w["btc"]), market["price"]
        if side == "BUY":
            spend = min(QUOTE_PER_TRADE, usdt)
            if spend < 10:
                c.rollback()
                raise HTTPException(400, "Số dư USDT mô phỏng dưới 10.")
            qty = spend / price
            usdt -= spend
            btc += qty
        else:
            if btc <= 0:
                c.rollback()
                raise HTTPException(400, "Ví mô phỏng chưa có BTC để bán.")
            qty = btc
            usdt += qty * price
            btc = 0.0
        c.execute("UPDATE wallet SET usdt=?, btc=? WHERE id=1", (usdt, btc))
        c.execute("""INSERT INTO trades(id,time,side,price,qty,usdt_after,btc_after,note)
                     VALUES(?,?,?,?,?,?,?,?)""",
                  (str(uuid.uuid4())[:8], datetime.now(timezone.utc).isoformat(),
                   side, price, qty, usdt, btc, "MÔ PHỎNG — không gửi lệnh lên Binance"))
        c.commit()
    send_push(f"Bạn đã duyệt {side} mô phỏng BTC/USDT. Giá {price:,.2f} USDT. Không có giao dịch tiền thật.", title="BTC Smart Trader · Đã ghi nhận")
    return {"ok": True, "message": f"Đã ghi nhận lệnh {side} mô phỏng.", "wallet": wallet()}

@app.post("/api/reset", dependencies=[Depends(require_auth)])
def reset():
    with closing(db()) as c:
        c.execute("UPDATE wallet SET usdt=?, btc=0 WHERE id=1", (INITIAL_USDT,))
        c.execute("DELETE FROM trades")
        c.commit()
    return {"ok": True, "message": "Đã đặt lại ví mô phỏng."}
