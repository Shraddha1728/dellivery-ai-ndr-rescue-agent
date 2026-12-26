import asyncio, httpx, json, uuid, time, re
from datetime import date, timedelta, datetime, timezone
from .config import settings
from pathlib import Path

class TMSClient:
    def __init__(self, api_key=None):
        self.base=settings.tms_base_url.rstrip('/')
        self.key=api_key or settings.tms_api_key
        self._lock=asyncio.Lock(); self._last=0.0
    async def _request(self,method,path,**kwargs):
        if not self.key: raise RuntimeError('Missing TMS API key. Set TMS_API_KEY in .env or pass tms_api_key.')
        async with self._lock:
            wait=max(0,2.05-(time.monotonic()-self._last))
            if wait: await asyncio.sleep(wait)
            self._last=time.monotonic()
        headers=kwargs.pop('headers',{}); headers['Authorization']=f'Bearer {self.key}'
        for attempt in range(5):
            try:
                async with httpx.AsyncClient(timeout=20) as client:
                    r=await client.request(method,self.base+path,headers=headers,**kwargs)
                if r.status_code==429:
                    await asyncio.sleep(float(r.headers.get('Retry-After','2'))); continue
                if r.status_code>=500:
                    if attempt==4: r.raise_for_status()
                    await asyncio.sleep(min(8,0.5*2**attempt)); continue
                r.raise_for_status(); return r.json() if r.content else {}
            except (httpx.TimeoutException,httpx.TransportError):
                if attempt==4: raise
                await asyncio.sleep(min(8,0.5*2**attempt))
        raise RuntimeError('TMS request failed after retries')
    async def get_ndr(self,awb=None,limit=50):
        if awb: return await self._request('GET',f'/v1/ndr?status=open&awb={awb}')
        page=1; all_rows=[]
        while page:
            data=await self._request('GET',f'/v1/ndr?status=open&page={page}&per_page=50')
            if isinstance(data,list):
                rows=data
            else:
                rows=data.get('items',data.get('ndr_events',data.get('data',[])))
            all_rows.extend(rows)
            if len(all_rows)>=limit:
                return all_rows[:limit]
            if isinstance(data,dict):
                page=data.get('next_page')
                if not page:
                    next_link=data.get('next') or data.get('next_url')
                    page=next_link if isinstance(next_link,int) else (page+1 if isinstance(next_link,str) and not next_link else None)
            else:
                page=None
            if not rows:
                page=None
        return all_rows
    async def shipment(self,awb): return await self._request('GET',f'/v1/shipments/{awb}')
    async def pincode(self,pincode): return await self._request('GET',f'/v1/pincodes/{pincode}')
    async def write(self,awb,action,payload,key):
        paths={'reattempt':'reattempt','address_update':'address','prepaid':'payment-mode','rto':'rto','opt_out':'opt-out'}
        if action=='reattempt':
            requested=date.fromisoformat(payload['date'])
            today=(datetime.now(timezone.utc)+timedelta(hours=5,minutes=30)).date()
            if requested<today or requested>today+timedelta(days=3):
                raise ValueError('Re-attempt date must be today through 3 days ahead')
            if requested.weekday()==6:
                raise ValueError('Sunday re-attempts are not allowed')
            if payload.get('slot') not in {'morning','afternoon','evening'}:
                raise ValueError('Invalid re-attempt slot')
        if action=='address_update':
            if not re.fullmatch(r'[1-9]\d{5}',payload.get('pincode','')):
                raise ValueError('Invalid 6-digit pincode')
        return await self._request('POST',f'/v1/shipments/{awb}/{paths[action]}',headers={'Idempotency-Key':key},json=payload)

def local_ndrs():
    p=Path(__file__).resolve().parents[1]/'data'/'ndr_events.jsonl'
    return [json.loads(x) for x in p.read_text(encoding='utf-8').splitlines() if x.strip()]
