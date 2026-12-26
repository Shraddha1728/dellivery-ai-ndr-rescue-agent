import asyncio, json, uuid
from pathlib import Path
from datetime import datetime, timezone
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from .config import settings
from . import store
from .tms import TMSClient, local_ndrs
from .agent import start_text, handle_message, send_reminder

TMS_KEYS={}
app=FastAPI(title='Dellivery NDR Rescue Agent',version='1.0.0',description='AI-assisted NDR rescue pilot')
BASE=Path(__file__).resolve().parents[1]
app.mount('/static',StaticFiles(directory=BASE/'static'),name='static')
@app.on_event('startup')
async def startup():
    store.init_db()
    await reconcile_pending_writes()
    asyncio.create_task(reminder_scheduler())
    asyncio.create_task(m4_reconciliation_scheduler())

async def reminder_scheduler():
    while True:
        try:
            for conversation in store.list_conversations(status='open'):
                if conversation.get('human_takeover') or conversation.get('outcome'):
                    continue
                c=store.get_conversation(conversation['id'])
                if not c:
                    continue
                created=datetime.fromisoformat(c['created_at'])
                age_minutes=(datetime.now(timezone.utc)-created).total_seconds()/60
                if age_minutes>=settings.reminder_delay_minutes:
                    await send_reminder(conversation['id'])
        except Exception:
            pass
        await asyncio.sleep(60)

def shipment_matches_action(shipment,action,payload):
    if not shipment:
        return False
    if action=='reattempt':
        next_attempt=shipment.get('next_attempt') or {}
        return next_attempt.get('date')==payload.get('date') and next_attempt.get('slot')==payload.get('slot')
    if action=='address_update':
        address=shipment.get('address') or {}
        return address.get('pincode')==payload.get('pincode') and address.get('line1')==payload.get('line1')
    if action=='prepaid':
        return shipment.get('payment_mode')==payload.get('mode')
    if action=='rto':
        return shipment.get('status') in {'rto','return','return_processing','RTO'}
    if action=='opt_out':
        return bool(shipment.get('opted_out'))
    return True

async def reconcile_pending_writes():
    reconciled=[]; failed=[]
    if settings.use_local_data or not settings.tms_api_key:
        return {'reconciled':reconciled,'failed':failed,'skipped':'local_demo'}
    client=TMSClient()
    for pending in store.pending_writes():
        try:
            payload=json.loads(pending['payload'])
            result=await client.write(
                pending['awb'],pending['action'],payload,pending['idempotency_key']
            )
            shipment=await client.shipment(pending['awb'])
            if not shipment_matches_action(shipment,pending['action'],payload):
                store.increment_pending_write(pending['idempotency_key'],'Shipment state did not yet match accepted write')
                failed.append(pending['idempotency_key'])
                continue
            store.record_write(pending['idempotency_key'],pending['awb'],pending['action'],result)
            store.clear_pending_write(pending['idempotency_key'])
            store.update_conversation(pending['conversation_id'],status='resolved',outcome=pending['action'])
            store.add_timeline(pending['awb'],'write_reconciled','Accepted write confirmed against shipment state')
            reconciled.append(pending['idempotency_key'])
        except Exception as exc:
            store.increment_pending_write(pending['idempotency_key'],exc)
            failed.append(pending['idempotency_key'])
    return {'reconciled':reconciled,'failed':failed,'pending':len(store.pending_writes())}

async def m4_reconciliation_scheduler():
    while True:
        await asyncio.sleep(60)
        await reconcile_pending_writes()
@app.get('/')
def home(): return FileResponse(BASE/'static'/'index.html')
@app.get('/health')
def health(): return {'status':'ok','mode':'local_demo' if settings.use_local_data else 'tms'}
@app.get('/api/m6/status')
def m6_status():
    events=store.safety_events()
    stop_count=sum(e['event']=='opt_out' for e in events)
    abuse_count=sum(e['event']=='abuse_closed' for e in events)
    promise_count=sum(e['event']=='promise_refused' for e in events)
    return {
        'pii_masking':'enabled',
        'no_false_promises':'enabled',
        'stop_opt_out':'enabled',
        'abuse_closure':'enabled',
        'safety_events':len(events),
        'stop_events':stop_count,
        'abuse_events':abuse_count,
        'promise_refusal_events':promise_count,
        'events':events,
    }
@app.get('/api/m4/status')
def m4_status():
    pending=store.pending_writes()
    return {
        'pending_write_count':len(pending),
        'pending_writes':[
            {
                'idempotency_key':p['idempotency_key'],
                'awb':p['awb'],
                'action':p['action'],
                'attempts':p['attempts'],
                'last_error':p.get('last_error'),
                'last_attempt_at':p.get('last_attempt_at'),
            }
            for p in pending
        ],
    }
@app.post('/api/m4/reconcile')
async def m4_reconcile():
    return await reconcile_pending_writes()
@app.post('/api/m4/live-verification')
async def m4_live_verification():
    if settings.use_local_data:
        raise HTTPException(409,'Set USE_LOCAL_DATA=false and provide TMS_API_KEY')
    client=TMSClient()
    rows=await client.get_ndr()
    if not rows:
        raise HTTPException(502,'Live TMS returned no open NDRs')
    awb=rows[0]['awb']
    payload={
        'line1':'M4 Reconciliation Address',
        'landmark':'M4 API Verification',
        'city':(rows[0].get('address') or {}).get('city','Bengaluru'),
        'pincode':'560038',
    }
    key=f'm4-live-reconciliation-{awb}-address'
    first=await client.write(awb,'address_update',payload,key)
    cid='m4_live_'+uuid.uuid4().hex[:8]
    store.add_pending_write(key,awb,'address_update',payload,cid)
    result=await reconcile_pending_writes()
    shipment=await client.shipment(awb)
    return {
        'initial_write':first,
        'reconciliation':result,
        'shipment_address':(shipment.get('address') or {}),
        'same_idempotency_key':key,
        'pending_after':len(store.pending_writes()),
    }
@app.get('/api/eval/harness')
def eval_harness():
    if not settings.enable_eval_hooks:
        raise HTTPException(404,'Evaluation hooks disabled')
    from tests.eval_harness import run_harness
    return run_harness()
@app.post('/api/m2/live-verification')
async def live_m2_verification():
    if settings.use_local_data:
        raise HTTPException(409,'Set USE_LOCAL_DATA=false and provide TMS_API_KEY')
    client=TMSClient()
    rows=await client.get_ndr()
    if not rows:
        raise HTTPException(502,'Live TMS returned no open NDRs')
    awb=rows[0]['awb']
    pin=await client.pincode('560038')
    shipment=await client.shipment(awb)
    key=f'm2-live-verification-{awb}-address'
    payload={
        'line1':'M2 Live Verification Address',
        'landmark':'M2 API Check',
        'city':(rows[0].get('address') or {}).get('city','Bengaluru'),
        'pincode':'560038',
    }
    first=await client.write(awb,'address_update',payload,key)
    second=await client.write(awb,'address_update',payload,key)
    return {
        'ndr_pagination':len(rows)>0,
        'pincode':pin,
        'shipment_read':bool(shipment),
        'idempotent_write':first==second,
        'same_idempotency_key':key,
    }
@app.get('/api/ndr')
async def ndr_list():
    if settings.use_local_data:
        rows=local_ndrs()[:200]
    else:
        try:
            rows=await TMSClient().get_ndr(limit=50)
        except Exception:
            rows=local_ndrs()[:50]
    # Do not expose direct identifiers in the browser-facing ops list.
    safe=[]
    for row in rows:
        item=dict(row); customer=dict(item.get('customer',{})); customer.pop('phone',None); customer.pop('name',None); item['customer']=customer
        safe.append(item)
    return safe
@app.get('/api/ndr/local')
def ndr_local_list():
    safe=[]
    for row in local_ndrs()[:200]:
        item=dict(row)
        customer=dict(item.get('customer',{}))
        customer.pop('phone',None)
        customer.pop('name',None)
        item['customer']=customer
        safe.append(item)
    return safe
class StartBody(BaseModel): awb:str; tms_api_key:str|None=None
class MessageBody(BaseModel): text:str
class TakeoverBody(BaseModel): active:bool=True
async def start_for_awb(awb,key=None,force_tms=False):
    local_awb=awb.startswith('DLVSAMPLE')
    if (settings.use_local_data or local_awb) and not force_tms:
        ndr=next((x for x in local_ndrs() if x['awb']==awb),None)
    else:
        data=await TMSClient(key).get_ndr(awb)
        if isinstance(data,dict) and 'awb' not in data:
            data=data.get('items',data.get('ndr_events',data.get('data',[])))
        ndr=data if isinstance(data,dict) else (data[0] if data else None)
    if not ndr: raise HTTPException(404,'No open NDR found for this AWB')
    cid='conv_'+uuid.uuid4().hex[:12]
    if key: TMS_KEYS[cid]=key
    lang=ndr.get('customer',{}).get('preferred_language') or 'en'
    store.create_conversation(cid,awb,ndr,lang)
    greeting=start_text(ndr,lang); store.add_message(cid,'agent',greeting)
    return {'conversation_id':cid,'messages':[{'text':greeting}]}
@app.post('/api/chat/start')
async def chat_start(body:StartBody): return await start_for_awb(body.awb,body.tms_api_key)
@app.post('/api/eval/conversations')
async def eval_start(body:StartBody):
    if not settings.enable_eval_hooks: raise HTTPException(404,'Evaluation hooks disabled')
    return await start_for_awb(body.awb,body.tms_api_key,force_tms=True)
async def send_message(cid,text):
    c=store.get_conversation(cid)
    if not c: raise HTTPException(404,'Conversation not found')
    ndr=json.loads(c['ndr_json']) if c.get('ndr_json') else {}
    is_local_seed=c['awb'].startswith('DLVSAMPLE')
    tms=None if ((settings.use_local_data or is_local_seed) and cid not in TMS_KEYS) else TMSClient(TMS_KEYS.get(cid))
    return await handle_message(cid,text,tms)
@app.post('/api/chat/{cid}/messages')
async def chat_message(cid:str,body:MessageBody): return {'messages':[{'text':x} for x in await send_message(cid,body.text)]}
@app.post('/api/eval/conversations/{cid}/messages')
async def eval_message(cid:str,body:MessageBody):
    if not settings.enable_eval_hooks: raise HTTPException(404,'Evaluation hooks disabled')
    return {'messages':[{'text':x} for x in await send_message(cid,body.text)]}
@app.get('/api/conversations')
def conversations(status:str|None=None,outcome:str|None=None,awb:str|None=None):
    return store.list_conversations(status=status,outcome=outcome,awb=awb)
@app.get('/api/conversations/{cid}')
def conversation(cid:str):
    c=store.get_conversation(cid)
    if not c: raise HTTPException(404,'Conversation not found')
    c['messages']=store.messages(cid); c['timeline']=store.timeline(c['awb']); c.pop('ndr_json',None)
    return c
@app.post('/api/conversations/{cid}/takeover')
def takeover(cid:str,body:TakeoverBody):
    if not store.get_conversation(cid): raise HTTPException(404,'Conversation not found')
    store.update_conversation(cid,human_takeover=int(body.active),status='human_takeover' if body.active else 'open')
    c=store.get_conversation(cid); store.add_timeline(c['awb'],'human_takeover',str(body.active))
    return {'ok':True,'human_takeover':body.active}
@app.post('/api/conversations/{cid}/reminder')
async def reminder(cid:str):
    reply=await send_reminder(cid)
    return {'ok':reply is not None,'reminder':reply}
@app.get('/api/metrics')
def metrics():
    rows=store.list_conversations(); total=len(rows); resolved=sum(r['status']=='resolved' for r in rows); contacted=sum(1 for r in rows)
    durations=[]
    from datetime import datetime
    for r in rows:
        if r['status']=='resolved':
            try:
                start=datetime.fromisoformat(r['created_at'])
                end=datetime.fromisoformat(r['updated_at'])
                durations.append(max(0,(end-start).total_seconds()/60))
            except (TypeError,ValueError):
                pass
    return {
        'contacted':contacted,
        'resolved':resolved,
        'rescued_percent':round(100*resolved/total,1) if total else 0,
        'time_to_resolve_minutes':round(sum(durations)/len(durations),1) if durations else None,
        'open':sum(r['status']=='open' for r in rows),
        'human_review':sum(r['status']=='human_review' for r in rows),
        'closed':sum(r['status']=='closed' for r in rows),
    }
