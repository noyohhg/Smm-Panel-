#!/usr/bin/env python3
"""SMM Mini App + Reseller System — Phase 1 MVP.
Python standard library only. SQLite DB, REST API, static frontend,
Telegram webhook skeleton, provider sync (SMM API v2), reseller API.
Run: python3 server.py   (PORT env, default 8080)
"""
import os, json, sqlite3, hashlib, hmac, base64, secrets, time
import urllib.request, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE, "data.db"))
SECRET = os.environ.get("SECRET_KEY", "dev-secret-change-me")
PORT = int(os.environ.get("PORT", "8080"))
PUBLIC_URL = os.environ.get("PUBLIC_URL", f"http://localhost:{PORT}")

def now(): return datetime.utcnow().isoformat(timespec="seconds") + "Z"
def db():
    c = sqlite3.connect(DB_PATH); c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA foreign_keys=ON")
    return c
def enc_token(t):
    raw = bytes(b ^ SECRET.encode()[i % len(SECRET)] for i, b in enumerate(t.encode()))
    return "enc:" + base64.b64encode(raw).decode()
def dec_token(s):
    if not s or not s.startswith("enc:"): return ""
    raw = base64.b64decode(s[4:])
    return bytes(b ^ SECRET.encode()[i % len(SECRET)] for i, b in enumerate(raw)).decode()

SCHEMA = """
CREATE TABLE IF NOT EXISTS bots(id INTEGER PRIMARY KEY, name TEXT, username TEXT,
 token_enc TEXT DEFAULT '', owner_tg TEXT DEFAULT '', active INTEGER DEFAULT 1,
 expiry TEXT DEFAULT '', created TEXT);
CREATE TABLE IF NOT EXISTS settings(bot_id INTEGER, key TEXT, value TEXT,
 PRIMARY KEY(bot_id,key));
CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY, bot_id INTEGER,
 name TEXT, platform TEXT DEFAULT 'other', logo_url TEXT DEFAULT '', sort INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS services(id INTEGER PRIMARY KEY, bot_id INTEGER, cat_id INTEGER,
 provider_id TEXT DEFAULT '', name TEXT, platform TEXT DEFAULT 'other',
 cost REAL DEFAULT 0, price_override REAL, min INTEGER DEFAULT 10, max INTEGER DEFAULT 100000,
 avg_time TEXT DEFAULT '', active INTEGER DEFAULT 1, logo_url TEXT DEFAULT '', kind TEXT DEFAULT 'smm');
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, bot_id INTEGER, tg_id TEXT,
 name TEXT, username TEXT DEFAULT '', balance REAL DEFAULT 0, ref_balance REAL DEFAULT 0,
 banned INTEGER DEFAULT 0, level TEXT DEFAULT 'Starter', xp INTEGER DEFAULT 0,
 api_key TEXT DEFAULT '', referrer_id INTEGER, total_deposit REAL DEFAULT 0,
 total_spent REAL DEFAULT 0, created TEXT, UNIQUE(bot_id,tg_id));
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, bot_id INTEGER, user_id INTEGER,
 service_id INTEGER, link TEXT, quantity INTEGER, charge REAL, cost REAL DEFAULT 0,
 status TEXT DEFAULT 'pending', provider_order_id TEXT DEFAULT '', created TEXT);
CREATE TABLE IF NOT EXISTS deposits(id INTEGER PRIMARY KEY, bot_id INTEGER, user_id INTEGER,
 method TEXT, amount REAL, trx_id TEXT, status TEXT DEFAULT 'pending', created TEXT);
CREATE TABLE IF NOT EXISTS transactions(id INTEGER PRIMARY KEY, bot_id INTEGER, user_id INTEGER,
 type TEXT, amount REAL, note TEXT DEFAULT '', created TEXT);
CREATE TABLE IF NOT EXISTS redeem_codes(id INTEGER PRIMARY KEY, bot_id INTEGER, code TEXT,
 amount REAL, max_use INTEGER DEFAULT 1, used INTEGER DEFAULT 0, active INTEGER DEFAULT 1,
 UNIQUE(bot_id,code));
CREATE TABLE IF NOT EXISTS banners(id INTEGER PRIMARY KEY, bot_id INTEGER, image_url TEXT,
 link TEXT DEFAULT '', active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS notices(id INTEGER PRIMARY KEY, bot_id INTEGER, text TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY, bot_id INTEGER, user_id INTEGER,
 subject TEXT, message TEXT, status TEXT DEFAULT 'open', reply TEXT DEFAULT '', created TEXT);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, role TEXT, bot_id INTEGER,
 user_id INTEGER, created TEXT);
"""

def get_setting(c, bot_id, key, default=""):
    r = c.execute("SELECT value FROM settings WHERE bot_id=? AND key=?", (bot_id, key)).fetchone()
    return r["value"] if r else default
def set_setting(c, bot_id, key, value):
    c.execute("INSERT INTO settings(bot_id,key,value) VALUES(?,?,?) "
              "ON CONFLICT(bot_id,key) DO UPDATE SET value=excluded.value", (bot_id, key, str(value)))
def margin(c, bot_id):
    try: return float(get_setting(c, bot_id, "profit_margin", "20"))
    except: return 20.0
def sell_rate(c, svc):
    if svc["price_override"] is not None: return float(svc["price_override"])
    return round(float(svc["cost"]) * (1 + margin(c, svc["bot_id"]) / 100), 4)

def seed(c):
    if c.execute("SELECT COUNT(*) n FROM bots").fetchone()["n"]: return
    c.execute("INSERT INTO bots(id,name,username,owner_tg,expiry,created) VALUES(1,'BEST SMM PANEL','demo_main_bot','1001',?,?)",
              ((datetime.utcnow()+timedelta(days=365)).date().isoformat(), now()))
    c.execute("INSERT INTO bots(id,name,username,owner_tg,expiry,created) VALUES(2,'Reseller Demo Panel','demo_reseller_bot','2002',?,?)",
              ((datetime.utcnow()+timedelta(days=30)).date().isoformat(), now()))
    defaults = {"panel_name":"BEST SMM PANEL","panel_logo":"","profit_margin":"20",
      "bkash_number":"01XXXXXXXXX","nagad_number":"01XXXXXXXXX","manual_payment":"on",
      "auto_payment":"off","refer_bonus":"0.20","order_commission":"5","theme_color":"#22c55e",
      "welcome_pic":"","support_username":"@support","provider_url":"","provider_key":"",
      "reseller_fee":"10","currency":"BDT"}
    for bid in (1,2):
        for k,v in defaults.items(): set_setting(c,bid,k,v)
    cats = [("Facebook Services","facebook"),("Instagram Services","instagram"),
      ("YouTube Services","youtube"),("TikTok Services","tiktok"),
      ("Telegram Services","telegram"),("X (Twitter) Services","x"),
      ("WhatsApp Services","whatsapp"),("Other Services","other")]
    svcs = [
      (0,"Facebook Page Followers | Demo",45,100,50000,"1-6 ঘণ্টা"),
      (0,"Facebook Post Likes | Demo",30,50,20000,"30 মিনিট"),
      (1,"Instagram Followers | Demo",60,100,50000,"1-12 ঘণ্টা"),
      (1,"Instagram Likes | Demo",25,50,30000,"15 মিনিট"),
      (2,"YouTube Subscribers | Demo",350,100,10000,"24 ঘণ্টা"),
      (2,"YouTube Views | Demo",120,500,100000,"6 ঘণ্টা"),
      (3,"TikTok Followers | Demo",80,100,50000,"2 ঘণ্টা"),
      (3,"TikTok Views | Demo",15,1000,1000000,"1 ঘণ্টা"),
      (4,"Telegram Channel Members | Demo",40,10,100000,"Instant"),
      (4,"Telegram Post Views | Demo",8,100,500000,"Instant"),
      (5,"X Followers | Demo",150,100,20000,"12 ঘণ্টা"),
      (7,"Website Traffic | Demo",50,1000,100000,"24 ঘণ্টা")]
    for bid in (1,2):
        cat_ids=[]
        for i,(n,p) in enumerate(cats):
            cur=c.execute("INSERT INTO categories(bot_id,name,platform,sort) VALUES(?,?,?,?)",(bid,n,p,i))
            cat_ids.append(cur.lastrowid)
        for ci,name,cost,mn,mx,avg in svcs:
            c.execute("INSERT INTO services(bot_id,cat_id,provider_id,name,platform,cost,min,max,avg_time) VALUES(?,?,?,?,?,?,?,?,?)",
                      (bid,cat_ids[ci],str(1000+ci),name,cats[ci][1],cost,mn,mx,avg))
    c.execute("INSERT INTO users(id,bot_id,tg_id,name,username,balance,api_key,total_deposit,created) VALUES(1,1,'1001','Demo Member','demo_member',500,?,500,?)",(secrets.token_hex(16),now()))
    c.execute("INSERT INTO users(id,bot_id,tg_id,name,username,balance,api_key,created) VALUES(2,1,'1002','Demo Referrer','demo_ref',120,?,?)",(secrets.token_hex(16),now()))
    c.execute("INSERT INTO users(id,bot_id,tg_id,name,username,balance,api_key,created) VALUES(3,2,'2001','Reseller Member','res_member',300,?,?)",(secrets.token_hex(16),now()))
    c.execute("UPDATE users SET referrer_id=2 WHERE id=1")
    s=c.execute("SELECT id FROM services WHERE bot_id=1 LIMIT 1").fetchone()["id"]
    c.execute("INSERT INTO orders(bot_id,user_id,service_id,link,quantity,charge,cost,status,created) VALUES(1,1,?,'https://example.com/demo',1000,54,45,'completed',?)",(s,now()))
    c.execute("INSERT INTO redeem_codes(bot_id,code,amount,max_use) VALUES(1,'WELCOME10',10,100)")
    c.execute("INSERT INTO notices(bot_id,text,created) VALUES(1,'Demo notice: স্বাগতম! এটা Phase 1 demo data।',?)",(now(),))
    c.commit()

def init_db():
    c=db(); c.executescript(SCHEMA); seed(c); c.close()

# ---------- provider API (standard SMM panel v2) ----------
def provider_call(url, key, params):
    data = urllib.parse.urlencode({"key": key, **params}).encode()
    req = urllib.request.Request(url, data=data, headers={"User-Agent":"SMMPanel/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8","replace"))

def tg_call(token, method, payload):
    try:
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/{method}",
            data=json.dumps(payload).encode(), headers={"Content-Type":"application/json"})
        with urllib.request.urlopen(req, timeout=5) as r: return json.loads(r.read())
    except Exception: return None

def validate_init_data(init_data, bot_token):
    """Telegram WebApp initData HMAC validation."""
    try:
        pairs = dict(urllib.parse.parse_qsl(init_data))
        h = pairs.pop("hash", "")
        check = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
        secret = hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()
        calc = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(calc, h): return None
        return json.loads(pairs.get("user","{}"))
    except Exception: return None

# ---------- HTTP handler ----------
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type","application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin","*")
        self.send_header("Access-Control-Allow-Headers","Content-Type,Authorization")
        self.send_header("Access-Control-Allow-Methods","GET,POST,OPTIONS")
        self.end_headers(); self.wfile.write(body)
    def do_OPTIONS(self): self.send_json({})
    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        ct = self.headers.get("Content-Type","")
        if "application/x-www-form-urlencoded" in ct:
            return dict(urllib.parse.parse_qsl(raw.decode()))
        try: return json.loads(raw or b"{}")
        except: return {}
    def session(self, c):
        auth = self.headers.get("Authorization","")
        tok = auth[7:] if auth.startswith("Bearer ") else ""
        if not tok: return None
        return c.execute("SELECT * FROM sessions WHERE token=?", (tok,)).fetchone()
    def need(self, c, roles):
        s = self.session(c)
        if not s or s["role"] not in roles:
            self.send_json({"error":"unauthorized","hint":"demo login করুন"}, 401); return None
        return s

    def do_GET(self):
        u = urllib.parse.urlparse(self.path); q = dict(urllib.parse.parse_qsl(u.query))
        p = u.path
        if p == "/api/health": return self.send_json({"ok":True,"time":now(),"demo":True})
        c = db()
        try:
            if p == "/api/config":
                bid = int(q.get("bot",1))
                bot = c.execute("SELECT id,name,username,active,expiry FROM bots WHERE id=?",(bid,)).fetchone()
                if not bot: return self.send_json({"error":"bot not found"},404)
                keys = ["panel_name","panel_logo","theme_color","bkash_number","nagad_number",
                        "manual_payment","auto_payment","refer_bonus","order_commission",
                        "support_username","currency","welcome_pic","reseller_fee"]
                cfg = {k:get_setting(c,bid,k) for k in keys}
                cfg["bot"] = dict(bot)
                cfg["categories"] = [dict(r) for r in c.execute(
                    "SELECT * FROM categories WHERE bot_id=? ORDER BY sort",(bid,))]
                cfg["banners"] = [dict(r) for r in c.execute(
                    "SELECT * FROM banners WHERE bot_id=? AND active=1",(bid,))]
                cfg["notices"] = [dict(r) for r in c.execute(
                    "SELECT * FROM notices WHERE bot_id=? ORDER BY id DESC LIMIT 5",(bid,))]
                return self.send_json(cfg)
            if p == "/api/services":
                bid = int(q.get("bot",1))
                rows = c.execute("SELECT s.*,cat.name cat_name,cat.logo_url cat_logo FROM services s "
                    "LEFT JOIN categories cat ON cat.id=s.cat_id WHERE s.bot_id=? AND s.active=1 "
                    "ORDER BY s.id",(bid,)).fetchall()
                out=[]
                for r in rows:
                    d=dict(r); d["rate"]=sell_rate(c,r); d.pop("cost",None); out.append(d)
                return self.send_json({"services":out})
            if p == "/api/me":
                s=self.need(c,("member","owner","master"))
                if not s: return
                usr=c.execute("SELECT * FROM users WHERE id=?",(s["user_id"],)).fetchone()
                d=dict(usr); d["role"]=s["role"]; d["bot_id"]=s["bot_id"]
                d["orders_count"]=c.execute("SELECT COUNT(*) n FROM orders WHERE user_id=?",(usr["id"],)).fetchone()["n"]
                d["referrals"]=c.execute("SELECT COUNT(*) n FROM users WHERE referrer_id=?",(usr["id"],)).fetchone()["n"]
                d["api_url"]=f"{PUBLIC_URL}/api/v2"
                return self.send_json(d)
            if p == "/api/my/orders":
                s=self.need(c,("member","owner","master"))
                if not s: return
                rows=c.execute("SELECT o.*,s.name service_name FROM orders o JOIN services s ON s.id=o.service_id "
                    "WHERE o.user_id=? ORDER BY o.id DESC LIMIT 100",(s["user_id"],)).fetchall()
                return self.send_json({"orders":[dict(r) for r in rows]})
            if p == "/api/my/transactions":
                s=self.need(c,("member","owner","master"))
                if not s: return
                rows=c.execute("SELECT * FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT 100",
                    (s["user_id"],)).fetchall()
                return self.send_json({"transactions":[dict(r) for r in rows]})
            if p == "/api/admin/dashboard":
                s=self.need(c,("owner","master"))
                if not s: return
                bid=s["bot_id"]
                def one(sql,*a):
                    r=c.execute(sql,a).fetchone(); return list(r)[0] if r else 0
                today=datetime.utcnow().date().isoformat()
                return self.send_json({
                  "bot_id":bid,"profit_margin":margin(c,bid),
                  "provider_balance":get_setting(c,bid,"provider_balance","—"),
                  "today_profit":round(one("SELECT COALESCE(SUM(charge-cost),0) FROM orders WHERE bot_id=? AND date(created)=?",bid,today),2),
                  "month_profit":round(one("SELECT COALESCE(SUM(charge-cost),0) FROM orders WHERE bot_id=? AND strftime('%Y-%m',created)=strftime('%Y-%m','now')",bid),2),
                  "total_profit":round(one("SELECT COALESCE(SUM(charge-cost),0) FROM orders WHERE bot_id=?",bid),2),
                  "today_orders":one("SELECT COUNT(*) FROM orders WHERE bot_id=? AND date(created)=?",bid,today),
                  "processing":one("SELECT COUNT(*) FROM orders WHERE bot_id=? AND status IN('pending','processing')",bid),
                  "completed":one("SELECT COUNT(*) FROM orders WHERE bot_id=? AND status='completed'",bid),
                  "total_users":one("SELECT COUNT(*) FROM users WHERE bot_id=?",bid),
                  "total_user_balance":round(one("SELECT COALESCE(SUM(balance),0) FROM users WHERE bot_id=?",bid),2),
                  "pending_deposits":one("SELECT COUNT(*) FROM deposits WHERE bot_id=? AND status='pending'",bid)})
            if p == "/api/admin/services":
                s=self.need(c,("owner","master"))
                if not s: return
                rows=c.execute("SELECT s.*,cat.name cat_name FROM services s LEFT JOIN categories cat "
                    "ON cat.id=s.cat_id WHERE s.bot_id=? ORDER BY s.id",(s["bot_id"],)).fetchall()
                out=[]
                for r in rows:
                    d=dict(r); d["rate"]=sell_rate(c,r); out.append(d)
                cats=[dict(r) for r in c.execute("SELECT * FROM categories WHERE bot_id=? ORDER BY sort",(s["bot_id"],))]
                return self.send_json({"services":out,"categories":cats,
                    "profit_margin":margin(c,s["bot_id"]),
                    "panel_logo":get_setting(c,s["bot_id"],"panel_logo"),
                    "panel_name":get_setting(c,s["bot_id"],"panel_name")})
            if p == "/api/admin/users":
                s=self.need(c,("owner","master"))
                if not s: return
                rows=c.execute("SELECT id,tg_id,name,username,balance,ref_balance,banned,level,total_deposit,total_spent,created "
                    "FROM users WHERE bot_id=? ORDER BY id DESC LIMIT 200",(s["bot_id"],)).fetchall()
                return self.send_json({"users":[dict(r) for r in rows]})
            if p == "/api/admin/deposits":
                s=self.need(c,("owner","master"))
                if not s: return
                rows=c.execute("SELECT d.*,u.name user_name FROM deposits d JOIN users u ON u.id=d.user_id "
                    "WHERE d.bot_id=? ORDER BY d.id DESC LIMIT 100",(s["bot_id"],)).fetchall()
                return self.send_json({"deposits":[dict(r) for r in rows]})
            if p == "/api/admin/settings":
                s=self.need(c,("owner","master"))
                if not s: return
                rows=c.execute("SELECT key,value FROM settings WHERE bot_id=?",(s["bot_id"],)).fetchall()
                d={r["key"]:r["value"] for r in rows}
                d.pop("provider_key",None)  # never return provider key
                d["provider_key_set"]=bool(get_setting(c,s["bot_id"],"provider_key"))
                d["redeem_codes"]=[dict(r) for r in c.execute("SELECT * FROM redeem_codes WHERE bot_id=?",(s["bot_id"],))]
                d["banners"]=[dict(r) for r in c.execute("SELECT * FROM banners WHERE bot_id=?",(s["bot_id"],))]
                d["notices"]=[dict(r) for r in c.execute("SELECT * FROM notices WHERE bot_id=? ORDER BY id DESC",(s["bot_id"],))]
                d["tickets"]=[dict(r) for r in c.execute("SELECT t.*,u.name user_name FROM tickets t JOIN users u ON u.id=t.user_id WHERE t.bot_id=? ORDER BY t.id DESC",(s["bot_id"],))]
                return self.send_json(d)
            if p == "/api/master/bots":
                s=self.need(c,("master",))
                if not s: return
                rows=c.execute("SELECT b.id,b.name,b.username,b.owner_tg,b.active,b.expiry,b.created,"
                    "(SELECT COUNT(*) FROM users WHERE bot_id=b.id) users,"
                    "(SELECT COUNT(*) FROM orders WHERE bot_id=b.id) orders,"
                    "(SELECT COALESCE(SUM(charge-cost),0) FROM orders WHERE bot_id=b.id) profit "
                    "FROM bots b ORDER BY b.id").fetchall()
                return self.send_json({"bots":[dict(r) for r in rows]})
            return self.static(p)
        finally: c.close()

    def static(self, p):
        if p in ("/","/index.html"): p="/static/index.html"
        fp=os.path.normpath(os.path.join(BASE,p.lstrip("/")))
        if not fp.startswith(os.path.join(BASE,"static")) or not os.path.isfile(fp):
            return self.send_json({"error":"not found"},404)
        ct={".html":"text/html; charset=utf-8",".js":"text/javascript; charset=utf-8",
            ".css":"text/css; charset=utf-8"}.get(os.path.splitext(fp)[1],"application/octet-stream")
        data=open(fp,"rb").read()
        self.send_response(200); self.send_header("Content-Type",ct)
        self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data)

    def do_POST(self):
        u=urllib.parse.urlparse(self.path); p=u.path; b=self.body(); c=db()
        try:
            if p=="/api/auth/demo":
                role=b.get("role","member"); bid=int(b.get("bot",1))
                if role not in ("member","owner","master"):
                    return self.send_json({"error":"bad role"},400)
                usr=c.execute("SELECT * FROM users WHERE bot_id=? ORDER BY id LIMIT 1",(bid,)).fetchone()
                if not usr: return self.send_json({"error":"no demo user for bot"},404)
                tok=secrets.token_hex(24)
                c.execute("INSERT INTO sessions VALUES(?,?,?,?,?)",(tok,role,bid,usr["id"],now())); c.commit()
                return self.send_json({"token":tok,"role":role,"bot_id":bid,"demo":True,
                    "note":"DEMO LOGIN — production-এ Telegram initData ব্যবহার হবে"})
            if p=="/api/auth/telegram":
                bid=int(b.get("bot",1))
                bot=c.execute("SELECT * FROM bots WHERE id=?",(bid,)).fetchone()
                token=dec_token(bot["token_enc"]) if bot else ""
                if not token: return self.send_json({"error":"bot token not configured; demo login ব্যবহার করুন"},400)
                tg_user=validate_init_data(b.get("initData",""),token)
                if not tg_user: return self.send_json({"error":"invalid initData"},401)
                tg_id=str(tg_user["id"])
                usr=c.execute("SELECT * FROM users WHERE bot_id=? AND tg_id=?",(bid,tg_id)).fetchone()
                if not usr:
                    cur=c.execute("INSERT INTO users(bot_id,tg_id,name,username,api_key,created) VALUES(?,?,?,?,?,?)",
                        (bid,tg_id,tg_user.get("first_name","User"),tg_user.get("username",""),secrets.token_hex(16),now()))
                    usr=c.execute("SELECT * FROM users WHERE id=?",(cur.lastrowid,)).fetchone()
                role="owner" if bot["owner_tg"]==tg_id else "member"
                if os.environ.get("MASTER_TG_ID")==tg_id: role="master"
                tok=secrets.token_hex(24)
                c.execute("INSERT INTO sessions VALUES(?,?,?,?,?)",(tok,role,bid,usr["id"],now())); c.commit()
                return self.send_json({"token":tok,"role":role,"bot_id":bid})
            if p=="/api/order":
                s=self.need(c,("member","owner","master"))
                if not s: return
                return self.place_order(c,s["bot_id"],s["user_id"],b)
            if p=="/api/deposit":
                s=self.need(c,("member","owner","master"))
                if not s: return
                amt=float(b.get("amount") or 0)
                if amt<=0 or not b.get("trx_id"): return self.send_json({"error":"amount ও TrxID দিন"},400)
                cur=c.execute("INSERT INTO deposits(bot_id,user_id,method,amount,trx_id,created) VALUES(?,?,?,?,?,?)",
                    (s["bot_id"],s["user_id"],b.get("method","bkash"),amt,str(b["trx_id"]),now())); c.commit()
                return self.send_json({"ok":True,"deposit_id":cur.lastrowid,"status":"pending",
                    "msg":"ডিপোজিট সাবমিট হয়েছে, অ্যাডমিন approve করলে ব্যালেন্স যোগ হবে"})
            if p=="/api/redeem":
                s=self.need(c,("member","owner","master"))
                if not s: return
                c.execute("BEGIN IMMEDIATE")
                rc=c.execute("SELECT * FROM redeem_codes WHERE bot_id=? AND code=? AND active=1",
                    (s["bot_id"],str(b.get("code","")).upper())).fetchone()
                if not rc or rc["used"]>=rc["max_use"]:
                    c.rollback(); return self.send_json({"error":"কোডটি সঠিক নয় বা শেষ"},400)
                c.execute("UPDATE redeem_codes SET used=used+1 WHERE id=?",(rc["id"],))
                c.execute("UPDATE users SET balance=balance+? WHERE id=?",(rc["amount"],s["user_id"]))
                c.execute("INSERT INTO transactions(bot_id,user_id,type,amount,note,created) VALUES(?,?,'redeem',?,?,?)",
                    (s["bot_id"],s["user_id"],rc["amount"],rc["code"],now())); c.commit()
                return self.send_json({"ok":True,"amount":rc["amount"]})
            if p=="/api/transfer":
                s=self.need(c,("member","owner","master"))
                if not s: return
                amt=float(b.get("amount") or 0); to_tg=str(b.get("to_tg_id",""))
                c.execute("BEGIN IMMEDIATE")
                me=c.execute("SELECT * FROM users WHERE id=?",(s["user_id"],)).fetchone()
                to=c.execute("SELECT * FROM users WHERE bot_id=? AND tg_id=?",(s["bot_id"],to_tg)).fetchone()
                if amt<=0 or not to or to["id"]==me["id"] or me["balance"]<amt:
                    c.rollback(); return self.send_json({"error":"ট্রান্সফার সম্ভব নয় (ব্যালেন্স/ইউজার যাচাই করুন)"},400)
                c.execute("UPDATE users SET balance=balance-? WHERE id=?",(amt,me["id"]))
                c.execute("UPDATE users SET balance=balance+? WHERE id=?",(amt,to["id"]))
                c.execute("INSERT INTO transactions(bot_id,user_id,type,amount,note,created) VALUES(?,?,'transfer_out',?,?,?)",(s["bot_id"],me["id"],-amt,to_tg,now()))
                c.execute("INSERT INTO transactions(bot_id,user_id,type,amount,note,created) VALUES(?,?,'transfer_in',?,?,?)",(s["bot_id"],to["id"],amt,me["tg_id"],now()))
                c.commit(); return self.send_json({"ok":True})
            if p=="/api/ticket":
                s=self.need(c,("member","owner","master"))
                if not s: return
                cur=c.execute("INSERT INTO tickets(bot_id,user_id,subject,message,created) VALUES(?,?,?,?,?)",
                    (s["bot_id"],s["user_id"],b.get("subject","Support"),b.get("message",""),now())); c.commit()
                return self.send_json({"ok":True,"ticket_id":cur.lastrowid})
            if p=="/api/reseller/create-bot":
                s=self.need(c,("member","owner","master"))
                if not s: return
                token=str(b.get("bot_token","")).strip()
                if ":" not in token or len(token)<20:
                    return self.send_json({"error":"সঠিক BotFather token দিন"},400)
                fee=float(get_setting(c,s["bot_id"],"reseller_fee","10") or 0)
                me=c.execute("SELECT * FROM users WHERE id=?",(s["user_id"],)).fetchone()
                if me["balance"]<fee: return self.send_json({"error":f"রিসেলার ফি ৳{fee} — ব্যালেন্স কম"},400)
                info=tg_call(token,"getMe",{})
                username="pending_bot"; name=b.get("name") or "My SMM Panel"
                if info and info.get("ok"):
                    username=info["result"].get("username",""); name=b.get("name") or info["result"].get("first_name",name)
                c.execute("BEGIN IMMEDIATE")
                c.execute("UPDATE users SET balance=balance-? WHERE id=? AND balance>=?",(fee,me["id"],fee))
                cur=c.execute("INSERT INTO bots(name,username,token_enc,owner_tg,expiry,created) VALUES(?,?,?,?,?,?)",
                    (name,username,enc_token(token),me["tg_id"],
                     (datetime.utcnow()+timedelta(days=30)).date().isoformat(),now()))
                new_bid=cur.lastrowid
                # clone settings/categories/services from parent bot
                for r in c.execute("SELECT key,value FROM settings WHERE bot_id=?",(s["bot_id"],)):
                    if r["key"] not in ("provider_key",): set_setting(c,new_bid,r["key"],r["value"])
                set_setting(c,new_bid,"panel_name",name)
                cat_map={}
                for r in c.execute("SELECT * FROM categories WHERE bot_id=?",(s["bot_id"],)):
                    cc=c.execute("INSERT INTO categories(bot_id,name,platform,logo_url,sort) VALUES(?,?,?,?,?)",
                        (new_bid,r["name"],r["platform"],r["logo_url"],r["sort"])); cat_map[r["id"]]=cc.lastrowid
                for r in c.execute("SELECT * FROM services WHERE bot_id=? AND active=1",(s["bot_id"],)):
                    # reseller cost = parent sell rate, so parent profit is baked in
                    c.execute("INSERT INTO services(bot_id,cat_id,provider_id,name,platform,cost,min,max,avg_time,logo_url) VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (new_bid,cat_map.get(r["cat_id"]),r["provider_id"],r["name"],r["platform"],
                         sell_rate(c,r),r["min"],r["max"],r["avg_time"],r["logo_url"]))
                c.execute("INSERT INTO users(bot_id,tg_id,name,username,api_key,created) VALUES(?,?,?,?,?,?)",
                    (new_bid,me["tg_id"],me["name"],me["username"],secrets.token_hex(16),now()))
                c.execute("INSERT INTO transactions(bot_id,user_id,type,amount,note,created) VALUES(?,?,'reseller_fee',?,?,?)",
                    (s["bot_id"],me["id"],-fee,f"bot {new_bid}",now()))
                c.commit()
                if info and info.get("ok"):
                    tg_call(token,"setWebhook",{"url":f"{PUBLIC_URL}/webhook/{new_bid}"})
                    tg_call(token,"setChatMenuButton",{"menu_button":{"type":"web_app","text":"Open SMM Panel",
                        "web_app":{"url":f"{PUBLIC_URL}/?bot={new_bid}"}}})
                return self.send_json({"ok":True,"bot_id":new_bid,"username":username,
                    "mini_app_link":f"{PUBLIC_URL}/?bot={new_bid}",
                    "admin_link":f"{PUBLIC_URL}/?bot={new_bid}&view=admin",
                    "status":"active" if info and info.get("ok") else "pending (token যাচাই হয়নি — network/token দেখুন)"})
            if p=="/api/v2":  # public reseller API, standard SMM shape
                key=str(b.get("key","")); action=b.get("action","")
                usr=c.execute("SELECT * FROM users WHERE api_key=? AND api_key<>''",(key,)).fetchone()
                if not usr: return self.send_json({"error":"Invalid API key"},401)
                bid=usr["bot_id"]
                if action=="services":
                    rows=c.execute("SELECT * FROM services WHERE bot_id=? AND active=1",(bid,)).fetchall()
                    return self.send_json([{"service":r["id"],"name":r["name"],"type":"Default",
                        "category":r["platform"],"rate":str(sell_rate(c,r)),"min":r["min"],"max":r["max"]} for r in rows])
                if action=="balance":
                    return self.send_json({"balance":f"{usr['balance']:.2f}","currency":"BDT"})
                if action=="add":
                    return self.place_order(c,bid,usr["id"],
                        {"service_id":b.get("service"),"link":b.get("link"),"quantity":b.get("quantity")},api=True)
                if action=="status":
                    o=c.execute("SELECT * FROM orders WHERE id=? AND user_id=?",(b.get("order"),usr["id"])).fetchone()
                    if not o: return self.send_json({"error":"Order not found"},404)
                    return self.send_json({"charge":str(o["charge"]),"status":o["status"].title(),
                        "remains":0,"currency":"BDT"})
                return self.send_json({"error":"Unknown action"},400)
            # ---- admin ----
            if p.startswith("/api/admin/") or p.startswith("/api/master/"):
                return self.admin_post(c,p,b)
            if p.startswith("/webhook/"):
                return self.webhook(c,p,b)
            return self.send_json({"error":"not found"},404)
        except Exception as e:
            try: c.rollback()
            except: pass
            return self.send_json({"error":str(e)},500)
        finally: c.close()

    def place_order(self,c,bid,user_id,b,api=False):
        sid=int(b.get("service_id") or 0); qty=int(b.get("quantity") or 0); link=str(b.get("link","")).strip()
        svc=c.execute("SELECT * FROM services WHERE id=? AND bot_id=? AND active=1",(sid,bid)).fetchone()
        if not svc: return self.send_json({"error":"সার্ভিস পাওয়া যায়নি"},404)
        if not link or qty<svc["min"] or qty>svc["max"]:
            return self.send_json({"error":f"লিংক দিন, পরিমাণ {svc['min']}–{svc['max']} এর মধ্যে রাখুন"},400)
        rate=sell_rate(c,svc); charge=round(rate*qty/1000,4); cost=round(float(svc["cost"])*qty/1000,4)
        c.execute("BEGIN IMMEDIATE")
        usr=c.execute("SELECT * FROM users WHERE id=?",(user_id,)).fetchone()
        if usr["banned"] or usr["balance"]<charge:
            c.rollback(); return self.send_json({"error":"ব্যালেন্স কম বা অ্যাকাউন্ট ব্যান"},400)
        c.execute("UPDATE users SET balance=balance-?, total_spent=total_spent+? WHERE id=?",(charge,charge,user_id))
        cur=c.execute("INSERT INTO orders(bot_id,user_id,service_id,link,quantity,charge,cost,status,created) "
            "VALUES(?,?,?,?,?,?,?,'pending',?)",(bid,user_id,sid,link,qty,charge,cost,now()))
        oid=cur.lastrowid
        c.execute("INSERT INTO transactions(bot_id,user_id,type,amount,note,created) VALUES(?,?,'order',?,?,?)",
            (bid,user_id,-charge,f"order {oid}",now()))
        # referral commission
        if usr["referrer_id"]:
            comm=float(get_setting(c,bid,"order_commission","5") or 0)
            amt=round(charge*comm/100,4)
            if amt>0:
                c.execute("UPDATE users SET ref_balance=ref_balance+? WHERE id=?",(amt,usr["referrer_id"]))
                c.execute("INSERT INTO transactions(bot_id,user_id,type,amount,note,created) VALUES(?,?,'commission',?,?,?)",
                    (bid,usr["referrer_id"],amt,f"order {oid}",now()))
        c.commit()
        # provider order (best effort, outside transaction)
        purl=get_setting(c,bid,"provider_url"); pkey=get_setting(c,bid,"provider_key")
        if purl and pkey and svc["provider_id"]:
            try:
                res=provider_call(purl,pkey,{"action":"add","service":svc["provider_id"],"link":link,"quantity":qty})
                if res.get("order"):
                    c.execute("UPDATE orders SET provider_order_id=?,status='processing' WHERE id=?",(str(res["order"]),oid)); c.commit()
            except Exception: pass
        if api: return self.send_json({"order":oid})
        return self.send_json({"ok":True,"order_id":oid,"charge":charge,"rate":rate,"status":"pending"})

    def admin_post(self,c,p,b):
        if p.startswith("/api/master/"):
            s=self.need(c,("master",))
            if not s: return
            if p=="/api/master/bot-toggle":
                c.execute("UPDATE bots SET active=? WHERE id=?",(1 if b.get("active") else 0,int(b["bot_id"]))); c.commit()
                return self.send_json({"ok":True})
            if p=="/api/master/bot-delete":
                bid=int(b["bot_id"])
                if bid==1: return self.send_json({"error":"মেইন বট ডিলিট করা যাবে না"},400)
                for t in ("orders","deposits","transactions","services","categories","users","settings","banners","notices","redeem_codes","tickets"):
                    c.execute(f"DELETE FROM {t} WHERE bot_id=?",(bid,))
                c.execute("DELETE FROM bots WHERE id=?",(bid,)); c.commit()
                return self.send_json({"ok":True})
            if p=="/api/master/bot-renew":
                days=int(b.get("days",30)); bid=int(b["bot_id"])
                bot=c.execute("SELECT expiry FROM bots WHERE id=?",(bid,)).fetchone()
                base=datetime.utcnow()
                try:
                    cur=datetime.fromisoformat(bot["expiry"])
                    if cur>base: base=cur
                except: pass
                exp=(base+timedelta(days=days)).date().isoformat()
                c.execute("UPDATE bots SET expiry=?,active=1 WHERE id=?",(exp,bid)); c.commit()
                return self.send_json({"ok":True,"expiry":exp})
            return self.send_json({"error":"not found"},404)
        s=self.need(c,("owner","master"))
        if not s: return
        bid=s["bot_id"]
        if p=="/api/admin/settings":
            allowed=["panel_name","panel_logo","profit_margin","bkash_number","nagad_number",
              "manual_payment","auto_payment","refer_bonus","order_commission","theme_color",
              "welcome_pic","support_username","reseller_fee","provider_url"]
            for k in allowed:
                if k in b: set_setting(c,bid,k,b[k])
            if b.get("provider_key"): set_setting(c,bid,"provider_key",b["provider_key"])
            c.commit(); return self.send_json({"ok":True})
        if p=="/api/admin/logo":  # panel / category / service logo by image link
            url=str(b.get("logo_url","")).strip()
            if url and not url.startswith(("http://","https://")):
                return self.send_json({"error":"সঠিক image link (https://...) দিন"},400)
            kind=b.get("kind")
            if kind=="panel": set_setting(c,bid,"panel_logo",url)
            elif kind=="category":
                c.execute("UPDATE categories SET logo_url=? WHERE id=? AND bot_id=?",(url,int(b["id"]),bid))
            elif kind=="service":
                c.execute("UPDATE services SET logo_url=? WHERE id=? AND bot_id=?",(url,int(b["id"]),bid))
            else: return self.send_json({"error":"kind: panel|category|service"},400)
            c.commit(); return self.send_json({"ok":True,"kind":kind,"logo_url":url})
        if p=="/api/admin/service-save":
            sid=b.get("id")
            vals=(bid,b.get("cat_id"),str(b.get("provider_id","")),b.get("name",""),
                  b.get("platform","other"),float(b.get("cost") or 0),
                  (float(b["price_override"]) if b.get("price_override") not in (None,"") else None),
                  int(b.get("min") or 10),int(b.get("max") or 100000),b.get("avg_time",""),
                  1 if b.get("active",True) else 0,b.get("logo_url",""))
            if sid:
                c.execute("UPDATE services SET cat_id=?,provider_id=?,name=?,platform=?,cost=?,"
                    "price_override=?,min=?,max=?,avg_time=?,active=?,logo_url=? WHERE id=? AND bot_id=?",
                    vals[1:]+(int(sid),bid))
            else:
                cur=c.execute("INSERT INTO services(bot_id,cat_id,provider_id,name,platform,cost,"
                    "price_override,min,max,avg_time,active,logo_url) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",vals)
                sid=cur.lastrowid
            c.commit(); return self.send_json({"ok":True,"id":sid})
        if p=="/api/admin/service-toggle":
            c.execute("UPDATE services SET active=? WHERE id=? AND bot_id=?",
                (1 if b.get("active") else 0,int(b["id"]),bid)); c.commit()
            return self.send_json({"ok":True})
        if p=="/api/admin/category-save":
            if b.get("id"):
                c.execute("UPDATE categories SET name=?,platform=?,logo_url=? WHERE id=? AND bot_id=?",
                    (b.get("name",""),b.get("platform","other"),b.get("logo_url",""),int(b["id"]),bid))
                cid=int(b["id"])
            else:
                cur=c.execute("INSERT INTO categories(bot_id,name,platform,logo_url) VALUES(?,?,?,?)",
                    (bid,b.get("name",""),b.get("platform","other"),b.get("logo_url",""))); cid=cur.lastrowid
            c.commit(); return self.send_json({"ok":True,"id":cid})
        if p=="/api/admin/provider-sync":
            url=b.get("provider_url") or get_setting(c,bid,"provider_url")
            key=b.get("provider_key") or get_setting(c,bid,"provider_key")
            if not url or not key: return self.send_json({"error":"Provider API URL ও Key দিন"},400)
            set_setting(c,bid,"provider_url",url); set_setting(c,bid,"provider_key",key); c.commit()
            try: data=provider_call(url,key,{"action":"services"})
            except Exception as e: return self.send_json({"error":f"Provider connect হয়নি: {e}"},502)
            if not isinstance(data,list): return self.send_json({"error":"Provider response ঠিক নয়","raw":str(data)[:300]},502)
            added=updated=0; seen=set()
            for it in data:
                pid=str(it.get("service","")); seen.add(pid)
                cat_name=it.get("category","Other")
                cat=c.execute("SELECT id FROM categories WHERE bot_id=? AND name=?",(bid,cat_name)).fetchone()
                if not cat:
                    cur=c.execute("INSERT INTO categories(bot_id,name,platform) VALUES(?,?,?)",(bid,cat_name,"other"))
                    cat_id=cur.lastrowid
                else: cat_id=cat["id"]
                ex=c.execute("SELECT id FROM services WHERE bot_id=? AND provider_id=? AND provider_id<>''",(bid,pid)).fetchone()
                if ex:
                    c.execute("UPDATE services SET name=?,cost=?,min=?,max=?,cat_id=? WHERE id=?",
                        (it.get("name",""),float(it.get("rate") or 0),int(it.get("min") or 10),
                         int(it.get("max") or 100000),cat_id,ex["id"])); updated+=1
                else:
                    c.execute("INSERT INTO services(bot_id,cat_id,provider_id,name,cost,min,max) VALUES(?,?,?,?,?,?,?)",
                        (bid,cat_id,pid,it.get("name",""),float(it.get("rate") or 0),
                         int(it.get("min") or 10),int(it.get("max") or 100000))); added+=1
            # provider-removed services -> off (only those that came from provider)
            off=0
            for r in c.execute("SELECT id,provider_id FROM services WHERE bot_id=? AND provider_id<>'' AND active=1",(bid,)):
                if r["provider_id"] not in seen:
                    c.execute("UPDATE services SET active=0 WHERE id=?",(r["id"],)); off+=1
            try:
                bal=provider_call(url,key,{"action":"balance"})
                set_setting(c,bid,"provider_balance",str(bal.get("balance","—")))
            except Exception: pass
            c.commit()
            return self.send_json({"ok":True,"added":added,"updated":updated,"turned_off":off})
        if p=="/api/admin/user-balance":
            amt=float(b.get("amount") or 0); uid=int(b["user_id"])
            c.execute("BEGIN IMMEDIATE")
            c.execute("UPDATE users SET balance=MAX(0,balance+?) WHERE id=? AND bot_id=?",(amt,uid,bid))
            c.execute("INSERT INTO transactions(bot_id,user_id,type,amount,note,created) VALUES(?,?,'admin_adjust',?,?,?)",
                (bid,uid,amt,b.get("note","admin"),now())); c.commit()
            return self.send_json({"ok":True})
        if p=="/api/admin/user-ban":
            c.execute("UPDATE users SET banned=? WHERE id=? AND bot_id=?",
                (1 if b.get("banned") else 0,int(b["user_id"]),bid)); c.commit()
            return self.send_json({"ok":True})
        if p=="/api/admin/deposit-action":
            dep_id=int(b["deposit_id"]); action=b.get("action")
            c.execute("BEGIN IMMEDIATE")
            d=c.execute("SELECT * FROM deposits WHERE id=? AND bot_id=?",(dep_id,bid)).fetchone()
            if not d or d["status"]!="pending":
                c.rollback(); return self.send_json({"error":"ডিপোজিট পাওয়া যায়নি বা আগেই প্রসেস হয়েছে"},400)
            if action=="approve":
                c.execute("UPDATE deposits SET status='approved' WHERE id=?",(dep_id,))
                c.execute("UPDATE users SET balance=balance+?,total_deposit=total_deposit+? WHERE id=?",
                    (d["amount"],d["amount"],d["user_id"]))
                c.execute("INSERT INTO transactions(bot_id,user_id,type,amount,note,created) VALUES(?,?,'deposit',?,?,?)",
                    (bid,d["user_id"],d["amount"],d["trx_id"],now()))
            else:
                c.execute("UPDATE deposits SET status='rejected' WHERE id=?",(dep_id,))
            c.commit(); return self.send_json({"ok":True,"status":action})
        if p=="/api/admin/redeem-create":
            code=str(b.get("code","")).upper().strip() or secrets.token_hex(4).upper()
            c.execute("INSERT OR REPLACE INTO redeem_codes(bot_id,code,amount,max_use,active) VALUES(?,?,?,?,1)",
                (bid,code,float(b.get("amount") or 0),int(b.get("max_use") or 1))); c.commit()
            return self.send_json({"ok":True,"code":code})
        if p=="/api/admin/banner-add":
            cur=c.execute("INSERT INTO banners(bot_id,image_url,link) VALUES(?,?,?)",
                (bid,b.get("image_url",""),b.get("link",""))); c.commit()
            return self.send_json({"ok":True,"id":cur.lastrowid})
        if p=="/api/admin/banner-delete":
            c.execute("DELETE FROM banners WHERE id=? AND bot_id=?",(int(b["id"]),bid)); c.commit()
            return self.send_json({"ok":True})
        if p=="/api/admin/notice-add":
            cur=c.execute("INSERT INTO notices(bot_id,text,created) VALUES(?,?,?)",(bid,b.get("text",""),now()))
            c.commit(); return self.send_json({"ok":True,"id":cur.lastrowid})
        if p=="/api/admin/ticket-reply":
            c.execute("UPDATE tickets SET reply=?,status='answered' WHERE id=? AND bot_id=?",
                (b.get("reply",""),int(b["ticket_id"]),bid)); c.commit()
            return self.send_json({"ok":True})
        return self.send_json({"error":"not found"},404)

    def webhook(self,c,p,b):
        try: bid=int(p.split("/")[2])
        except: return self.send_json({"error":"bad bot id"},400)
        bot=c.execute("SELECT * FROM bots WHERE id=?",(bid,)).fetchone()
        if not bot or not bot["active"]: return self.send_json({"ok":True,"ignored":True})
        msg=b.get("message") or {}
        text=(msg.get("text") or "").strip()
        chat=(msg.get("chat") or {}).get("id"); frm=msg.get("from") or {}
        token=dec_token(bot["token_enc"])
        panel=get_setting(c,bid,"panel_name","SMM PANEL")
        if text.startswith("/start"):
            ref=None
            parts=text.split()
            if len(parts)>1 and parts[1].startswith("ref_"): ref=parts[1][4:]
            tg_id=str(frm.get("id",""))
            usr=c.execute("SELECT * FROM users WHERE bot_id=? AND tg_id=?",(bid,tg_id)).fetchone() if tg_id else None
            if tg_id and not usr:
                referrer=None
                if ref:
                    r=c.execute("SELECT id FROM users WHERE bot_id=? AND tg_id=?",(bid,ref)).fetchone()
                    if r: referrer=r["id"]
                cur=c.execute("INSERT INTO users(bot_id,tg_id,name,username,api_key,referrer_id,created) VALUES(?,?,?,?,?,?,?)",
                    (bid,tg_id,frm.get("first_name","User"),frm.get("username",""),secrets.token_hex(16),referrer,now()))
                if referrer:
                    bonus=float(get_setting(c,bid,"refer_bonus","0") or 0)
                    if bonus>0:
                        c.execute("UPDATE users SET ref_balance=ref_balance+? WHERE id=?",(bonus,referrer))
                c.commit()
                usr=c.execute("SELECT * FROM users WHERE id=?",(cur.lastrowid,)).fetchone()
            bal=usr["balance"] if usr else 0
            welcome=(f"👋 হ্যালো {frm.get('first_name','')}!\n{panel}-এ আপনাকে স্বাগতম 🎉\n"
                     f"💰 আপনার ব্যালেন্স: ৳{bal:.2f}\n"
                     f"🔗 আপনার রেফারেল লিংক: https://t.me/{bot['username']}?start=ref_{tg_id}")
            kb={"inline_keyboard":[
                [{"text":"💳 ব্যালেন্স রিচার্জ","web_app":{"url":f"{PUBLIC_URL}/?bot={bid}&tab=funds"}},
                 {"text":"📦 অর্ডার করুন","web_app":{"url":f"{PUBLIC_URL}/?bot={bid}"}}],
                [{"text":"🛠 সাপোর্ট","url":f"https://t.me/{get_setting(c,bid,'support_username','support').lstrip('@')}"},
                 {"text":"📊 ড্যাশবোর্ড","web_app":{"url":f"{PUBLIC_URL}/?bot={bid}&tab=settings"}}]]}
            pic=get_setting(c,bid,"welcome_pic")
            if token and chat:
                if pic: tg_call(token,"sendPhoto",{"chat_id":chat,"photo":pic,"caption":welcome,"reply_markup":kb})
                else: tg_call(token,"sendMessage",{"chat_id":chat,"text":welcome,"reply_markup":kb})
            return self.send_json({"ok":True,"action":"welcome","text":welcome,"keyboard":kb})
        if text.startswith("/admin"):
            is_owner = str(frm.get("id",""))==str(bot["owner_tg"]) or os.environ.get("MASTER_TG_ID")==str(frm.get("id",""))
            if not is_owner: return self.send_json({"ok":True,"action":"denied"})
            kb={"inline_keyboard":[[{"text":"🌐 Open Web Admin Panel",
                "web_app":{"url":f"{PUBLIC_URL}/?bot={bid}&view=admin"}}]]}
            if token and chat:
                tg_call(token,"sendMessage",{"chat_id":chat,"text":"👑 বট ওনার কন্ট্রোল প্যানেল","reply_markup":kb})
            return self.send_json({"ok":True,"action":"admin","keyboard":kb})
        return self.send_json({"ok":True})

if __name__=="__main__":
    init_db()
    print(f"SMM Panel MVP running on http://0.0.0.0:{PORT}  (demo login available)")
    ThreadingHTTPServer(("0.0.0.0",PORT),H).serve_forever()
