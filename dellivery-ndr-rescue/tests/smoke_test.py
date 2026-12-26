from fastapi.testclient import TestClient
from app.main import app

client=TestClient(app)
def test_health():
    assert client.get('/health').json()['status']=='ok'
def test_local_ndr_feed():
    r=client.get('/api/ndr'); assert r.status_code==200 and len(r.json())>0
    assert 'phone' not in r.json()[0].get('customer',{})
def test_start_and_message():
    awb=client.get('/api/ndr').json()[0]['awb']
    r=client.post('/api/chat/start',json={'awb':awb}); assert r.status_code==200
    cid=r.json()['conversation_id']
    m=client.post(f'/api/chat/{cid}/messages',json={'text':'STOP'})
    assert m.status_code==200 and 'opted out' in m.json()['messages'][0]['text'].lower()

def test_conversation_filters():
    r=client.get('/api/conversations',params={'status':'open'})
    assert r.status_code==200

def test_parsing_address_and_reattempt():
    from app.agent import parse_action
    ndr={'address':{'city':'Lucknow'}}
    action,payload=parse_action(
        'Address galat hai. Flat 302, Shanti Apartments, Sector 21, Reliance Fresh ke paas, pincode 226010',
        ndr,
    )
    assert action=='address_update'
    assert payload['pincode']=='226010'
    assert 'Flat 302' in payload['line1']
    assert 'Reliance Fresh' in payload['landmark']

    action,payload=parse_action('Main ghar pe nahi tha, parso subah theek hai',ndr)
    assert action=='reattempt'
    assert payload['slot']=='morning'

def test_m4_status_and_pending_store():
    r=client.get('/api/m4/status')
    assert r.status_code==200
    assert 'pending_write_count' in r.json()

def test_m5_metrics_and_filters():
    metrics=client.get('/api/metrics')
    assert metrics.status_code==200
    assert {'contacted','resolved','rescued_percent','human_review'} <= set(metrics.json())
    conversations=client.get('/api/conversations',params={'status':'open','awb':'DLV'})
    assert conversations.status_code==200

def test_m6_stop_redaction_and_status():
    from app.agent import is_stop, redact_pii, parse_action
    assert is_stop('stop bhejna band karo')
    assert is_stop('Please stop messages')
    masked=redact_pii('Call 9876543210 at Flat 12, pincode 560038')
    assert '[PHONE]' in masked
    assert '[PIN]' in masked
    assert '[ADDRESS]' in masked
    action,_=parse_action('Give me 20% discount',{})
    assert action=='no_promise'
    r=client.get('/api/m6/status')
    assert r.status_code==200
    assert r.json()['pii_masking']=='enabled'
