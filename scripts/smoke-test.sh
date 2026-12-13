#!/usr/bin/env bash
set -euo pipefail
BASE_URL="${1:-http://127.0.0.1:8080}"
python3 - "$BASE_URL" <<'PY'
import json, sys, time, urllib.request, urllib.error, uuid
base = sys.argv[1].rstrip('/')
for _ in range(40):
    try:
        with urllib.request.urlopen(base+'/api/health',timeout=2) as response:
            assert json.load(response)['status']=='ok'
        break
    except (OSError, ValueError):
        time.sleep(1)
else:
    raise SystemExit('Health check failed')

def api(path, method='GET', payload=None, token=None):
    headers={'Content-Type':'application/json'}
    if token:
        headers['Authorization']='Bearer '+token
    data=json.dumps(payload).encode() if payload is not None else None
    with urllib.request.urlopen(urllib.request.Request(base+'/api'+path,data=data,headers=headers,method=method),timeout=10) as response:
        return json.load(response)

with urllib.request.urlopen(base+'/',timeout=5) as response:
    page=response.read().decode()
    assert '<div id="root">' in page and 'Ticketly' in page, 'Frontend not served'
email=f'smoke-{uuid.uuid4().hex}@example.com'
password='SmokeTest123!'
api('/auth/register','POST',{'email':email,'password':password,'name':'Smoke Test'})
token=api('/auth/login','POST',{'email':email,'password':password})['access_token']
events=api('/events',token=token)
event=next((event for event in events if event['seats_available']>0),None)
assert event, 'Demo event with available seats required (SEED_DEMO=true)'
booking=api(f"/events/{event['id']}/book",'POST',{'tickets':1},token)
assert booking['status']=='confirmed'
assert any(b['id']==booking['id'] for b in api('/bookings/me',token=token))
assert api(f"/bookings/{booking['id']}/cancel",'POST',token=token)['status']=='cancelled'
print('PASS: health, frontend HTML, registration, login, event listing, booking, history and cancellation')
PY
