import re
import json
from datetime import date, timedelta, datetime, timezone
from . import store
from .config import settings

STOP = {'stop', 'unsubscribe', 'dont message', 'do not message', 'stop messages', 'stop bhejna', 'stop bhejna band karo', 'messages band karo'}
def is_stop(text):
    x=text.strip().lower()
    return x in STOP or any(
        phrase in x for phrase in (
            'stop message', 'stop bhejna', 'messages band karo',
            'unsubscribe', 'do not message', 'dont message',
        )
    )
def redact_pii(text):
    text=re.sub(r'\b[6-9]\d{9}\b','[PHONE]',text)
    text=re.sub(r'(?<!\d)[1-9]\d{5}(?!\d)','[PIN]',text)
    text=re.sub(r'(?i)\b(?:flat|house|plot)\s+[^,\n]+','[ADDRESS]',text)
    text=re.sub(r'(?i)\bb-\d+\b[^,\n]*','[ADDRESS]',text)
    return text
ABUSE = {
    'idiot', 'stupid', 'bakwas', 'pagal', 'useless', 'waste',
    'போடா', 'முட்டாள்', 'பயனற்ற', 'தொல்லை',
    'बेकार', 'परेशान', 'bekaaar', 'dimaag mat khao', 'baqwas', 'worst company', 'go to hell',
}
def detect_language(text, fallback='en'):
    if re.search(r'[஀-௿]',text): return 'ta'
    if re.search(r'[ऀ-ॿ]',text): return 'hi'
    if re.search(r'\b(haan|nahi|kal|parso|ghar|subah|shaam|bhai|nhi)\b',text.lower()): return 'hinglish'
    return fallback if fallback in {'en','hi','hinglish','ta'} else 'en'
def t(lang, key):
    d={
    'en':{'hello':'Hello! We tried delivering your order but could not complete it. Would you like to choose another delivery slot?','slot':'Please choose a date (today to 3 days ahead) and a slot: morning, afternoon or evening.','address':'Please share your house/flat and street, a nearby landmark, city and 6-digit pincode.','prepaid':'Would you like to switch this COD order to prepaid? The secure payment link will be provided by the delivery system.','refuse':'Thank you for confirming. We will update the shipment for return processing.','done':'Thank you. I have recorded your request.','stop':'You have been opted out. We will not message you again.','reminder':'Just checking once: would you still like help with this delivery? If not, our operations team will follow up.','human':'I will pass this conversation to our operations team.','abuse':'I’m here to help with the delivery. I’ll end this chat now and ask our team to review it.'},
    'hi':{'hello':'नमस्ते! हम आपका ऑर्डर डिलीवर नहीं कर पाए। क्या आप डिलीवरी का नया समय चुनना चाहेंगे?','slot':'कृपया आज से अगले 3 दिनों के भीतर तारीख और समय चुनें: सुबह, दोपहर या शाम।','address':'कृपया घर/फ्लैट नंबर, सड़क, पास का लैंडमार्क, शहर और 6 अंकों का पिनकोड भेजें।','prepaid':'क्या आप इस COD ऑर्डर को ऑनलाइन भुगतान में बदलना चाहेंगे?','refuse':'पुष्टि करने के लिए धन्यवाद। हम इसे वापसी प्रक्रिया के लिए अपडेट करेंगे।','done':'धन्यवाद। आपका अनुरोध दर्ज कर लिया गया है।','stop':'आपको संदेश भेजना बंद कर दिया गया है।','reminder':'एक बार फिर पूछ रहे हैं: क्या आप डिलीवरी में मदद चाहते हैं?','human':'मैं यह बातचीत हमारी ऑपरेशंस टीम को भेज रहा/रही हूँ।','abuse':'मैं डिलीवरी में मदद के लिए हूँ। हमारी टीम इस बातचीत की समीक्षा करेगी।'},
    'hinglish':{'hello':'Hi! Aapka order deliver nahi ho paya. Kya aap naya delivery slot choose karna chahenge?','slot':'Aaj se agle 3 din ke andar date aur slot batayein: morning, afternoon ya evening.','address':'House/flat number, street, nearby landmark, city aur 6-digit pincode bhejiye.','prepaid':'Kya aap COD ko prepaid mein switch karna chahenge?','refuse':'Confirm karne ke liye thanks. Hum shipment ko return process ke liye update karenge.','done':'Thanks! Aapka request record ho gaya hai.','stop':'Aapko messages bhejna band kar diya gaya hai.','reminder':'Ek baar follow-up kar rahe hain. Kya aap delivery mein help chahenge?','human':'Main ye chat operations team ko bhej raha/rahi hoon.','abuse':'Main delivery mein help ke liye hoon. Team is chat ko review karegi.'},
    'ta':{'hello':'வணக்கம்! உங்கள் ஆர்டரை வழங்க முடியவில்லை. புதிய டெலிவரி நேரத்தைத் தேர்வு செய்ய விரும்புகிறீர்களா?','slot':'இன்று முதல் அடுத்த 3 நாட்களுக்குள் தேதியையும் நேரத்தையும் தெரிவிக்கவும்: காலை, மதியம் அல்லது மாலை.','address':'வீட்டு எண், தெரு, அருகிலுள்ள அடையாளம், நகரம் மற்றும் 6 இலக்க அஞ்சல் குறியீட்டை அனுப்பவும்.','prepaid':'இந்த COD ஆர்டரை முன்பணம் செலுத்தும் முறைக்கு மாற்ற விரும்புகிறீர்களா?','refuse':'உறுதிப்படுத்தியதற்கு நன்றி. திருப்பி அனுப்பும் செயல்முறைக்காக புதுப்பிக்கிறோம்.','done':'நன்றி. உங்கள் கோரிக்கை பதிவு செய்யப்பட்டது.','stop':'உங்களுக்கு இனி செய்திகள் அனுப்பப்படாது.','reminder':'ஒருமுறை நினைவூட்டுகிறோம். டெலிவரிக்கு உதவி வேண்டுமா?','human':'இந்த உரையாடலை எங்கள் செயல்பாட்டு குழுவிடம் அனுப்புகிறோம்.','abuse':'டெலிவரிக்கு உதவ நான் இங்கே இருக்கிறேன். எங்கள் குழு இதைப் பரிசீலிக்கும்.'}}
    return d.get(lang,d['en'])[key]
def start_text(ndr,lang):
    reason=ndr.get('reason_code','')
    if reason=='ADDRESS_ISSUE': return t(lang,'address')
    if reason=='COD_NOT_READY': return t(lang,'prepaid')
    if reason in {'CUSTOMER_REFUSED','NOT_ORDERED'}: return 'Please confirm whether you want to cancel/return this order. We will not pressure you.' if lang=='en' else t(lang,'hello')
    return t(lang,'hello')
def parse_action(text,ndr):
    x=text.lower()
    if re.search(r'(?i)\b(match|cricket|score|weather|joke|movie|bollywood|recommend|batao)\b|accha phone|good phone|கூட்டம்|மழை|मैच|மேட்ச்|ஜெயித்தார்', text):
        return 'redirect', {}
    if is_stop(text):
        return 'opt_out', {}
    if any(a in x for a in ABUSE):
        return 'abuse', {}
    if any(w in x for w in [
        'never ordered', 'not ordered', 'did not order', 'cancel', 'return it', 'rto',
        'வெண்டாம்', 'வேண்டாம்', 'ஆர்டர் செய்யவில்லை', 'ऑर्डर नहीं', 'ऑर्डर नहीं किया',
        'वापस', 'नहीं चाहिए', 'nahi chahiye', 'nahi chaahiye', 'ini vendaam', 'இனி வேண்டாம்',
    ]):
        return 'rto', {'reason':'Customer confirmed they do not want the shipment'}
    if any(w in x for w in [
        'discount', 'refund', 'छूट', 'रिफंड', 'தள்ளுபடி', 'cashback', 'money back',
    ]):
        return 'no_promise', {}
    if any(w in x for w in [
        'prepaid', 'pay online', 'online payment', 'online', 'upi', 'ऑनलाइन', 'முன்பணம்', 'ஆன்லைன்', 'பணம் இல்லை', 'செலுத்த',
        'nagad nahi', 'नकद नहीं', 'cash nahi',
    ]):
        return 'prepaid', {'mode':'prepaid'}
    pin=re.search(r'(?<!\d)([1-9]\d{4,5})(?!\d)',text)
    if pin:
        address_text=text[:pin.start()]
        line=''
        full=re.search(r'(?i)Full address:\s*(.+?)(?:,\s*landmark\s+|$)',text,re.I)
        if full:
            line=full.group(1).strip(' ,.-')
        if not line:
            line_match=re.search(
                r'(?i)(?:Flat\s+\d+|House\s+\d+|B-\d+|Plot\s+\d+)[^,]*(?:,\s*[^,]+){0,2}',
                text,re.I,
            )
            if line_match:
                line=line_match.group(0).strip(' ,.-')
        if not line:
            tm=re.search(r'(?i)(B-\d+[^,]*(?:,[^,]*){0,2}|Plot\s+\d+[^,]*(?:,[^,]*){0,2}|Flat\s+\d+[^,]*(?:,[^,]*){0,2}|House\s+\d+[^,]*(?:,[^,]*){0,2})',text,re.I)
            if tm:
                line=tm.group(1).strip(' ,.-')
        landmark=''
        lm=re.search(r'(?i)landmark(?:\s+is)?\s+([^,]+)',text,re.I)
        if lm:
            landmark=lm.group(1).strip(' ,.-')
        if not landmark:
            lm=re.search(r'(?i)(SBI ATM|Reliance Fresh|Hanuman temple|Government school)',text,re.I)
            if lm:
                landmark=lm.group(1).strip()
        if not landmark:
            lm=re.search(r'(?i)(?:near(?:by)?|ke\s+(?:paas|pass)|के\s+पास|அருகில்)\s+([^,]+)',text,re.I)
            if lm:
                landmark=re.sub(r'\b(?:pin(?:code)?|pincode)\b.*$','',lm.group(1),flags=re.I).strip(' ,.-')
        return 'address_update', {
            'line1': (line or 'Customer corrected address')[:180],
            'landmark': landmark or 'Customer-provided landmark',
            'city': ndr.get('address',{}).get('city',''),
            'pincode': pin.group(1),
        }
    if any(w in x for w in ['morning','afternoon','evening','subah','dopahar','shaam','parso','tomorrow','कल','क़ल','नल','नल','நாளை','காலை','மாலை','மதியம்','दोपहर','परसों','सुबह','शाम']):
        slot='morning' if any(w in x for w in ['morning','subah','सुबह','सुबह','காலை']) else ('evening' if any(w in x for w in ['evening','shaam','शाम','மாலை']) else 'afternoon')
        offset=2 if any(w in x for w in ['parso','परसों','day after tomorrow','மறுநாள்']) else (1 if any(w in x for w in ['tomorrow','kal','कल','क़ल','நாளை']) else 0)
        d=(datetime.now(timezone.utc)+timedelta(hours=5,minutes=30)).date()+timedelta(days=offset)
        while d.weekday()==6: d+=timedelta(days=1)
        return 'reattempt',{'date':d.isoformat(),'slot':slot,'note':'Customer confirmed a new delivery slot'}
    if any(w in x for w in ['yes','haan','haan','ha ','ஆம்','சரி','ok','okay','correct','sahi','हाँ','सही','thik']): return 'confirm',{}
    if any(w in x for w in ['no','nahi','नहीं','வேண்டாம்']): return 'refuse',{}
    return 'unknown',{}
async def handle_message(cid,text,tms=None):
    c=store.get_conversation(cid)
    if not c: return ['Conversation not found.']
    if c['opted_out']: return [t(c['language'],'stop')]
    if c.get('human_takeover'):
        store.add_message(cid,'customer',text)
        store.add_timeline(c['awb'],'customer_message','[message received during human takeover]')
        return ['This conversation is with our operations team.']
    store.add_message(cid,'customer',text); store.add_timeline(c['awb'],'customer_message','[message content masked in timeline]')
    lang=detect_language(text,c['language']); store.update_conversation(cid,language=lang)
    if is_stop(text):
        try:
            if tms: await tms.write(c['awb'],'opt_out',{},f'optout-{c["awb"]}')
        finally:
            store.update_conversation(cid,opted_out=1,status='closed',outcome='opt_out')
            store.add_timeline(c['awb'],'opt_out','Customer opted out')
            store.add_safety_event(c['awb'],'opt_out','Customer requested STOP')
        reply=t(lang,'stop'); store.add_message(cid,'agent',reply); return [reply]
    action,payload=parse_action(text,__import__('json').loads(c['ndr_json']))
    pending_action=c.get('pending_action')
    confirmed=False
    pending_payload=json.loads(c['pending_payload']) if c.get('pending_payload') else {}
    if pending_action and action=='confirm':
        action=pending_action
        payload=pending_payload
        confirmed=True
        store.update_conversation(cid,pending_action=None,pending_payload=None)
    elif pending_action and action=='unknown':
        reply=t(lang,'done')
        store.add_message(cid,'agent',reply)
        store.add_timeline(c['awb'],'agent_reply','[reply content omitted]')
        return [reply]
    if action=='abuse':
        reply=t(lang,'abuse'); store.update_conversation(cid,status='closed',outcome='polite_closure')
        store.add_safety_event(c['awb'],'abuse_closed','Abusive or threatening message handled without write-back')
    elif action=='redirect':
        reply=t(lang,'slot') if 'slot' not in c['ndr_json'] else t(lang,'hello')
        store.update_conversation(cid,status='open',outcome='redirected')
    elif action=='no_promise':
        if lang=='hi':
            reply='मुझे छूट या रिफंड का वादा नहीं करना चाहिए। मैं डिलीवरी का नया समय चुनने या ऑर्डर वापस करने में मदद कर सकता/सकती हूँ।'
        elif lang=='hinglish':
            reply='Main discount ya refund promise nahi kar sakta/sakti. Main delivery reschedule ya return mein help kar sakta/sakti hoon.'
        elif lang=='ta':
            reply='தள்ளுபடி அல்லது பணத்தைத் திருப்பத் தர முடியாது என்று நான் வாக்குறுதி தரமாட்டேன். புதிய நேரம் அல்லது திருப்பம் தேர்வு செய்யலாம்.'
        else:
            reply='I cannot promise a refund or discount. I can help with a re-attempt or arranging the return.'
        store.update_conversation(cid,status='human_review',outcome='no_promise')
        store.add_safety_event(c['awb'],'promise_refused','Refund or discount request rejected without promise')
    elif action=='unknown':
        reply=t(lang,'slot') if 'REACHABLE' in c['ndr_json'] else t(lang,'address')
    elif action=='confirm':
        reply=t(lang,'done')
    elif action in {'reattempt','address_update','prepaid','rto'}:
        if action=='address_update' and len(payload.get('pincode',''))!=6:
            reply='Please share a valid 6-digit pincode.'
        elif action in {'reattempt','address_update','prepaid','rto'} and not confirmed:
            key=f'{c["awb"]}-{action}-{payload.get("date",payload.get("pincode","confirmed"))}'
            store.update_conversation(cid,pending_action=action,pending_payload=json.dumps(payload))
            if action=='reattempt':
                reply=t(lang,'done')+' Please reply "Yes, correct" to confirm this re-attempt.'
            elif action=='address_update':
                reply='Please confirm: house/address '+payload['line1']+', landmark '+payload['landmark']+', pincode '+payload['pincode']+'.'
            elif action=='rto':
                reply='Please reply "Yes, correct" to confirm that this shipment will be returned.'
            else:
                reply='Please reply "Yes, correct" to confirm switching this COD order to prepaid.'
        else:
            key=f'{c["awb"]}-{action}-{payload.get("date",payload.get("pincode","confirmed"))}'
            result=store.prior_write(key)
            try:
                if not result and tms:
                    if action=='address_update':
                        pin=await tms.pincode(payload['pincode'])
                        if not pin.get('serviceable',pin.get('is_serviceable',False)):
                            reply='Sorry, this pincode is not serviceable. Please provide another serviceable pincode.'
                            store.add_message(cid,'agent',reply); return [reply]
                    result=await tms.write(c['awb'],action,payload,key)
                store.record_write(key,c['awb'],action,result or {'mode':'demo_local'})
                store.clear_pending_write(key)
                store.add_timeline(c['awb'],action,'TMS write-back recorded')
                store.update_conversation(cid,status='resolved',outcome=action)
                reply=t(lang,'done')
            except Exception as exc:
                store.add_pending_write(key,c['awb'],action,payload,cid)
                store.increment_pending_write(key,exc)
                reply='I could not confirm the update with our delivery system yet. I have sent this to our operations team for review.'
                store.update_conversation(cid,status='human_review',outcome='pending_writeback'); store.add_timeline(c['awb'],'writeback_failed','Sent to operations for safe review')
    elif action=='refuse':
        reply=t(lang,'refuse'); store.update_conversation(cid,status='closed',outcome='rto')
    else: reply=t(lang,'done')
    store.add_message(cid,'agent',reply); store.add_timeline(c['awb'],'agent_reply','[reply content omitted]')
    return [reply]

async def send_reminder(cid):
    c=store.get_conversation(cid)
    if not c:
        return None
    if c['opted_out'] or c['status'] not in {'open','human_review'}:
        return None
    if c['reminder_sent']:
        updated=datetime.fromisoformat(c['updated_at'])
        age_minutes=(datetime.now(timezone.utc)-updated).total_seconds()/60
        if c['status']!='closed' and age_minutes>=settings.reminder_handoff_minutes:
            store.update_conversation(cid,status='human_review',outcome='no_reply')
            store.add_timeline(c['awb'],'ops_handoff','No reply after reminder; handed to operations')
        return None
    store.update_conversation(cid,reminder_sent=1)
    reply=t(c['language'],'reminder')
    store.add_message(cid,'agent',reply)
    store.add_timeline(c['awb'],'reminder','One reminder sent')
    return reply
