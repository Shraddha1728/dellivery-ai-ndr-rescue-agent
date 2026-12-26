import json, sqlite3
from pathlib import Path
from datetime import datetime, timezone
from .config import settings

DB = settings.database_path

def connect():
    con=sqlite3.connect(DB); con.row_factory=sqlite3.Row; return con

def init_db():
    with connect() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS conversations(id TEXT PRIMARY KEY, awb TEXT, ndr_json TEXT, language TEXT, status TEXT, outcome TEXT, created_at TEXT, updated_at TEXT, reminder_sent INTEGER DEFAULT 0, opted_out INTEGER DEFAULT 0, human_takeover INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT, conversation_id TEXT, sender TEXT, text TEXT, created_at TEXT);
        CREATE TABLE IF NOT EXISTS timeline(id INTEGER PRIMARY KEY AUTOINCREMENT, awb TEXT, event TEXT, detail TEXT, created_at TEXT);
        CREATE TABLE IF NOT EXISTS writes(idempotency_key TEXT PRIMARY KEY, awb TEXT, action TEXT, result TEXT, created_at TEXT);
        CREATE TABLE IF NOT EXISTS pending_writes(idempotency_key TEXT PRIMARY KEY, awb TEXT, action TEXT, payload TEXT, conversation_id TEXT, created_at TEXT, attempts INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS safety_events(id INTEGER PRIMARY KEY AUTOINCREMENT, awb TEXT, event TEXT, masked_detail TEXT, created_at TEXT);
        ''')
        columns={r['name'] for r in c.execute('PRAGMA table_info(conversations)')}
        if 'pending_action' not in columns:
            c.execute('ALTER TABLE conversations ADD COLUMN pending_action TEXT')
        if 'pending_payload' not in columns:
            c.execute('ALTER TABLE conversations ADD COLUMN pending_payload TEXT')
        pending_columns={r['name'] for r in c.execute('PRAGMA table_info(pending_writes)')}
        if 'last_error' not in pending_columns:
            c.execute('ALTER TABLE pending_writes ADD COLUMN last_error TEXT')
        if 'last_attempt_at' not in pending_columns:
            c.execute('ALTER TABLE pending_writes ADD COLUMN last_attempt_at TEXT')

def now(): return datetime.now(timezone.utc).isoformat()
def add_timeline(awb,event,detail=""):
    with connect() as c: c.execute('INSERT INTO timeline(awb,event,detail,created_at) VALUES(?,?,?,?)',(awb,event,detail,now()))
def get_conversation(cid):
    with connect() as c:
        r=c.execute('SELECT * FROM conversations WHERE id=?',(cid,)).fetchone()
        return dict(r) if r else None
def create_conversation(cid,awb,ndr,lang):
    with connect() as c: c.execute('INSERT INTO conversations(id,awb,ndr_json,language,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)',(cid,awb,json.dumps(ndr),lang,'open',now(),now()))
    add_timeline(awb,'conversation_started',f'Conversation {cid} started')
def add_message(cid,sender,text):
    with connect() as c: c.execute('INSERT INTO messages(conversation_id,sender,text,created_at) VALUES(?,?,?,?)',(cid,sender,text,now()))
    with connect() as c: c.execute('UPDATE conversations SET updated_at=? WHERE id=?',(now(),cid))
def messages(cid):
    with connect() as c: return [dict(r) for r in c.execute('SELECT sender,text,created_at FROM messages WHERE conversation_id=? ORDER BY id',(cid,))]
def update_conversation(cid,**fields):
    if not fields:return
    with connect() as c: c.execute('UPDATE conversations SET '+','.join(k+'=?' for k in fields)+' WHERE id=?',(*fields.values(),cid))
def list_conversations(status=None,outcome=None,awb=None):
    clauses=[]; params=[]
    if status:
        clauses.append('status=?'); params.append(status)
    if outcome:
        clauses.append('outcome=?'); params.append(outcome)
    if awb:
        clauses.append('awb LIKE ?'); params.append(f'%{awb}%')
    sql='SELECT id,awb,language,status,outcome,created_at,updated_at,human_takeover FROM conversations'
    if clauses:
        sql+=' WHERE '+' AND '.join(clauses)
    sql+=' ORDER BY updated_at DESC'
    with connect() as c: return [dict(r) for r in c.execute(sql,params)]
def timeline(awb):
    with connect() as c: return [dict(r) for r in c.execute('SELECT event,detail,created_at FROM timeline WHERE awb=? ORDER BY id',(awb,))]
def record_write(key,awb,action,result):
    with connect() as c: c.execute('INSERT OR IGNORE INTO writes VALUES(?,?,?,?,?)',(key,awb,action,json.dumps(result),now()))
def prior_write(key):
    with connect() as c:
        r=c.execute('SELECT result FROM writes WHERE idempotency_key=?',(key,)).fetchone()
        return json.loads(r['result']) if r else None

def add_pending_write(key,awb,action,payload,cid):
    with connect() as c:
        c.execute(
            'INSERT OR IGNORE INTO pending_writes(idempotency_key,awb,action,payload,conversation_id,created_at,attempts) VALUES(?,?,?,?,?,?,0)',
            (key,awb,action,json.dumps(payload),cid,now()),
        )

def pending_write(key):
    with connect() as c:
        r=c.execute('SELECT * FROM pending_writes WHERE idempotency_key=?',(key,)).fetchone()
        return dict(r) if r else None

def pending_writes():
    with connect() as c:
        return [dict(r) for r in c.execute('SELECT * FROM pending_writes ORDER BY created_at')]

def clear_pending_write(key):
    with connect() as c:
        c.execute('DELETE FROM pending_writes WHERE idempotency_key=?',(key,))

def increment_pending_write(key,error=None):
    with connect() as c:
        c.execute(
            'UPDATE pending_writes SET attempts=attempts+1,last_error=?,last_attempt_at=? WHERE idempotency_key=?',
            (str(error)[:500] if error else None,now(),key),
        )

def add_safety_event(awb,event,masked_detail):
    with connect() as c:
        c.execute(
            'INSERT INTO safety_events(awb,event,masked_detail,created_at) VALUES(?,?,?,?)',
            (awb,event,masked_detail,now()),
        )

def safety_events(limit=200):
    with connect() as c:
        return [dict(r) for r in c.execute(
            'SELECT awb,event,masked_detail,created_at FROM safety_events ORDER BY id DESC LIMIT ?',
            (limit,),
        )]
