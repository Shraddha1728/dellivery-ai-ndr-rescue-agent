import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agent import parse_action
from datetime import datetime, timedelta, timezone

print("IST_TODAY", (datetime.now(timezone.utc)+timedelta(hours=5,minutes=30)).date())

print(parse_action(
    "I was travelling. Deliver tomorrow in the afternoon please",
    {"address": {"city": "X"}},
))
print(parse_action(
    "Address galat hai. Flat 302, Shanti Apartments, Sector 21, SBI ATM ke paas, pincode 41102",
    {"address": {"city": "Pune"}},
))
text="I was travelling. Deliver tomorrow in the afternoon please"
x=text.lower()
print("OFFSET_CHECK", [w for w in ['parso','परसों','day after tomorrow','மறுநாள்'] if w in x], [w for w in ['tomorrow','kal','कल','क़ल','நாளை'] if w in x])

