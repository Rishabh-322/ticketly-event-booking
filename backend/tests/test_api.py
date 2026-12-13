from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from app.main import create_app


def future(days=5):
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


def auth(token):
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def setup(tmp_path):
    app = create_app(tmp_path / 'test.db', secret='test-secret-long-enough-for-hs256-1234', admin_email='admin@example.com', admin_password='AdminPass123!', seed_demo=False)
    with TestClient(app) as client:
        def login(email, password):
            response = client.post('/api/auth/login', json={'email':email,'password':password})
            assert response.status_code == 200, response.text
            return auth(response.json()['access_token'])
        for email in ['a@example.com', 'b@example.com']:
            assert client.post('/api/auth/register', json={'email':email,'password':'Password123!','name':'Test User'}).status_code == 201
        yield client, login('admin@example.com','AdminPass123!'), login('a@example.com','Password123!'), login('b@example.com','Password123!')


def event(client, admin, **kwargs):
    payload = dict(event_code='EV-001', name='Jazz Night', venue='Bangalore Hall', category='concert', date_time=future(), ticket_price=125.50, seats_available=5)
    payload.update(kwargs)
    response = client.post('/api/events', json=payload, headers=admin)
    assert response.status_code == 201, response.text
    return response.json()


def seats(client, headers, eid):
    return next(e['seats_available'] for e in client.get('/api/events', headers=headers).json() if e['id']==eid)


def book(client, user, eid, tickets):
    return client.post(f'/api/events/{eid}/book', headers=user, json={'tickets':tickets})


def test_authentication_and_role(setup):
    c, admin, a, b = setup
    assert c.get('/api/events').status_code == 401
    assert c.get('/api/events', headers=auth('invalid')).status_code == 401
    assert c.post('/api/auth/login', json={'email':'a@example.com','password':'wrong'}).status_code == 401
    assert c.post('/api/auth/register',json={'email':'a@example.com','password':'Password123!','name':'Duplicate'}).status_code == 409
    assert c.post('/api/auth/register',json={'email':'x@example.com','password':'Password123!','name':'X','role':'admin'}).status_code == 422
    assert c.post('/api/events', headers=a, json={}).status_code in (403,422)
    e=event(c,admin)
    assert c.delete(f"/api/events/{e['id']}",headers=a).status_code == 403
    assert c.post(f"/api/events/{e['id']}/add-seats",headers=a,json={'seats':5}).status_code == 403


def test_unique_code_and_crud(setup):
    c, admin, a, _ = setup
    e=event(c,admin); other=event(c,admin,event_code='OTHER')
    payload={k:e[k] for k in ('event_code','name','venue','category','date_time','ticket_price','seats_available')}
    assert c.post('/api/events',headers=admin,json=payload).status_code == 409
    assert c.put(f"/api/events/{other['id']}",headers=admin,json=payload).status_code == 409
    payload['name']='Updated'; assert c.put(f"/api/events/{e['id']}",headers=admin,json=payload).json()['name']=='Updated'
    assert c.post(f"/api/events/{e['id']}/add-seats",headers=admin,json={'seats':3}).json()['seats_available']==8
    assert c.delete(f"/api/events/{other['id']}",headers=admin).status_code == 204
    assert len(c.get('/api/events',headers=a).json())==1


def test_search_and_upcoming(setup):
    c, admin, a, _ = setup
    e=event(c,admin); event(c,admin,event_code='SPORT',name='Football',venue='Arena',category='sports',ticket_price=500)
    event(c,admin,event_code='PAST',date_time=future(-2))
    assert len(c.get('/api/events',headers=a).json())==2
    for query in [{'name':'jazz'},{'venue':'hall'},{'category':'concert'},{'min_price':100,'max_price':200},{'date_from':future(1),'date_to':future(6),'name':'jazz'}]:
        result=c.get('/api/events/search',headers=a,params=query)
        assert result.status_code==200, result.text
        assert [x['id'] for x in result.json()]==[e['id']]
    assert c.get('/api/events/search',headers=a,params={'min_price':500,'max_price':100}).status_code==422


@pytest.mark.parametrize('invalid',[0,-1,1.5,True,'2',6])
def test_invalid_tickets_do_not_change_inventory(setup,invalid):
    c, admin, a, _=setup; e=event(c,admin)
    assert book(c,a,e['id'],invalid).status_code in (409,422)
    assert seats(c,a,e['id'])==5
    assert c.get('/api/bookings/me',headers=a).json()==[]


def test_booking_price_and_cancellation(setup):
    c, admin, a, b=setup; e=event(c,admin); eid=e['id']
    response=book(c,a,eid,2); assert response.status_code==201, response.text
    booking=response.json(); assert booking['total_price']==251 and booking['status']=='confirmed'
    assert seats(c,a,eid)==3
    assert c.get('/api/bookings/me',headers=b).json()==[]
    assert c.get('/api/bookings/me',headers=a).json()[0]['id']==booking['id']
    url=f"/api/bookings/{booking['id']}/cancel"
    assert c.post(url,headers=b).status_code==403
    assert c.post(url,headers=a).json()['status']=='cancelled'
    assert seats(c,a,eid)==5
    assert c.post(url,headers=a).status_code==409
    assert seats(c,a,eid)==5


def test_past_event_cannot_be_booked_or_cancelled(setup):
    c, admin, a, _=setup
    past=event(c,admin,event_code='PAST',date_time=future(-1))
    assert book(c,a,past['id'],1).status_code==409
    e=event(c,admin); booking=book(c,a,e['id'],1).json()
    payload={k:e[k] for k in ('event_code','name','venue','category','date_time','ticket_price','seats_available')}
    payload.update(date_time=future(-1),seats_available=4)
    assert c.put(f"/api/events/{e['id']}",headers=admin,json=payload).status_code==200
    assert c.post(f"/api/bookings/{booking['id']}/cancel",headers=a).status_code==409


def test_concurrent_bookings_cannot_oversell(setup):
    c, admin, a, b=setup; e=event(c,admin,seats_available=3)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda user:book(c,user,e['id'],2).status_code,[a,b]))
    assert sorted(results)==[201,409]
    assert seats(c,a,e['id'])==1


def test_delete_with_booking_preserves_history(setup):
    c, admin, a, _=setup; e=event(c,admin)
    booking=book(c,a,e['id'],1).json()
    assert c.delete(f"/api/events/{e['id']}",headers=admin).status_code==409
    assert c.get('/api/bookings/me',headers=a).json()[0]['id']==booking['id']


def test_price_snapshot_after_event_edit(setup):
    c, admin, a, _=setup; e=event(c,admin); eid=e['id']
    assert book(c,a,eid,2).status_code==201
    payload={k:e[k] for k in ('event_code','name','venue','category','date_time','ticket_price','seats_available')}
    payload.update(ticket_price=999,seats_available=3)
    assert c.put(f'/api/events/{eid}',headers=admin,json=payload).status_code==200
    assert c.get('/api/bookings/me',headers=a).json()[0]['total_price']==251


def test_missing_and_invalid_resources(setup):
    c, admin, a, _=setup
    assert book(c,a,999,1).status_code==404
    assert c.post('/api/bookings/999/cancel',headers=a).status_code==404
    assert c.post('/api/auth/register',json={'email':'invalid','password':'Password123!','name':'Test'}).status_code==422
    assert c.get('/api/events/search',headers=a,params={'date_from':'2027-01-01T00:00:00'}).status_code==422
    e=event(c,admin)
    assert c.post(f"/api/events/{e['id']}/add-seats",headers=admin,json={'seats':0}).status_code==422
    payload={k:e[k] for k in ('event_code','name','venue','category','date_time','ticket_price','seats_available')}
    payload['date_time']='2027-01-01T00:00:00'
    assert c.post('/api/events',headers=admin,json=payload).status_code==422


def test_persistent_database_across_app_restarts(tmp_path):
    opts=dict(db_path=tmp_path/'persistent.db',secret='test-secret-long-enough-for-hs256-1234',admin_email='admin@example.com',admin_password='AdminPass123!',seed_demo=False)
    with TestClient(create_app(**opts)) as c:
        assert c.post('/api/auth/register',json={'email':'a@example.com','password':'Password123!','name':'Persistent'}).status_code==201
        admin=auth(c.post('/api/auth/login',json={'email':'admin@example.com','password':'AdminPass123!'}).json()['access_token'])
        e=event(c,admin)
        a=auth(c.post('/api/auth/login',json={'email':'a@example.com','password':'Password123!'}).json()['access_token'])
        assert book(c,a,e['id'],2).status_code==201
    with TestClient(create_app(**opts)) as c:
        assert seats(c,a,e['id'])==3
        assert c.get('/api/bookings/me',headers=a).json()[0]['tickets']==2
