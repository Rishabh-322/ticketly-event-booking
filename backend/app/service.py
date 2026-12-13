"""Business operations. Every inventory mutation occurs within one transaction."""
import sqlite3
from datetime import timezone
from fastapi import HTTPException
from .database import utc_now
from .security import hash_password, verify_password


def fail(code, detail):
    raise HTTPException(code, detail)


def event_view(row):
    item=dict(row)
    item['ticket_price']=item.pop('price_cents')/100
    return item


def booking_view(row):
    item=dict(row)
    item['total_price']=item.pop('total_cents')/100
    return item


BOOKING_QUERY='''SELECT b.*, e.name AS event_name, e.event_code, e.venue, e.date_time AS event_date_time
FROM bookings b JOIN events e ON e.id=b.event_id'''


class TicketService:
    def __init__(self, db):
        self.db=db

    def register(self, data):
        try:
            with self.db.connection(write=True) as c:
                cursor=c.execute('INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)',(data.name,data.email,hash_password(data.password),'user'))
                return {'id':cursor.lastrowid,'name':data.name,'email':data.email,'role':'user'}
        except sqlite3.IntegrityError:
            fail(409,'Email already registered')

    def login(self, data):
        with self.db.connection() as c:
            row=c.execute('SELECT * FROM users WHERE email=?',(data.email,)).fetchone()
        if not row or not verify_password(data.password,row['password_hash']):
            fail(401,'Invalid email or password')
        return {k:row[k] for k in ('id','name','email','role')}

    def user(self, user_id):
        with self.db.connection() as c:
            return c.execute('SELECT id,name,email,role FROM users WHERE id=?',(user_id,)).fetchone()

    @staticmethod
    def get_event(c, eid):
        row=c.execute('SELECT * FROM events WHERE id=?',(eid,)).fetchone()
        if not row:
            fail(404,'Event not found')
        return row

    def events(self, name=None, venue=None, category=None, date_from=None, date_to=None, min_price=None, max_price=None):
        if date_from and date_to and date_from > date_to or min_price is not None and max_price is not None and min_price > max_price:
            fail(422,'Minimum must not exceed maximum')
        conditions=['date_time > ?']; values=[utc_now()]
        for field,value in [('name',name),('venue',venue),('category',category)]:
            if value:
                conditions.append(f'instr(lower({field}),lower(?)) > 0'); values.append(value)
        for field,operator,value in [('date_time','>=',date_from),('date_time','<=',date_to),('price_cents','>=',min_price),('price_cents','<=',max_price)]:
            if value is not None:
                if field=='date_time':
                    if value.tzinfo is None:
                        fail(422,'Search dates must include a timezone')
                    value=value.astimezone(timezone.utc).isoformat(timespec='microseconds')
                else:
                    value=int(value*100)
                conditions.append(f'{field} {operator} ?'); values.append(value)
        with self.db.connection() as c:
            return [event_view(r) for r in c.execute('SELECT * FROM events WHERE '+' AND '.join(conditions)+' ORDER BY date_time,id',values)]

    def save_event(self, data, eid=None):
        try:
            with self.db.connection(write=True) as c:
                if eid is None:
                    eid=c.execute('INSERT INTO events(event_code,name,venue,category,date_time,price_cents,seats_available) VALUES(?,?,?,?,?,?,?)',data.db_values()).lastrowid
                else:
                    self.get_event(c,eid)
                    c.execute('UPDATE events SET event_code=?,name=?,venue=?,category=?,date_time=?,price_cents=?,seats_available=? WHERE id=?',(*data.db_values(),eid))
                return event_view(self.get_event(c,eid))
        except sqlite3.IntegrityError:
            fail(409,'Event code already exists')

    def delete_event(self, eid):
        try:
            with self.db.connection(write=True) as c:
                self.get_event(c,eid)
                c.execute('DELETE FROM events WHERE id=?',(eid,))
        except sqlite3.IntegrityError:
            fail(409,'Cannot delete an event with booking history')

    def add_seats(self, eid, seats):
        with self.db.connection(write=True) as c:
            self.get_event(c,eid)
            c.execute('UPDATE events SET seats_available=seats_available+? WHERE id=?',(seats,eid))
            return event_view(self.get_event(c,eid))

    def book(self, user_id, eid, tickets):
        with self.db.connection(write=True) as c:
            event=self.get_event(c,eid)
            now=utc_now()
            if event['date_time'] <= now:
                fail(409,'Event has already started')
            if tickets > event['seats_available']:
                fail(409,'Not enough seats available')
            c.execute('UPDATE events SET seats_available=seats_available-? WHERE id=?',(tickets,eid))
            bid=c.execute('INSERT INTO bookings(user_id,event_id,tickets,total_cents,booked_at,status) VALUES(?,?,?,?,?,?)',(user_id,eid,tickets,tickets*event['price_cents'],now,'confirmed')).lastrowid
            return booking_view(c.execute(BOOKING_QUERY+' WHERE b.id=?',(bid,)).fetchone())

    def my_bookings(self, user_id):
        with self.db.connection() as c:
            return [booking_view(r) for r in c.execute(BOOKING_QUERY+' WHERE b.user_id=? ORDER BY b.booked_at DESC',(user_id,))]

    def cancel(self, user_id, bid):
        with self.db.connection(write=True) as c:
            row=c.execute(BOOKING_QUERY+' WHERE b.id=?',(bid,)).fetchone()
            if not row:
                fail(404,'Booking not found')
            if row['user_id']!=user_id:
                fail(403,'Only the booking owner can cancel')
            if row['status']!='confirmed':
                fail(409,'Booking has already been cancelled')
            if row['event_date_time']<=utc_now():
                fail(409,'Event has already started')
            c.execute("UPDATE bookings SET status='cancelled' WHERE id=?",(bid,))
            c.execute('UPDATE events SET seats_available=seats_available+? WHERE id=?',(row['tickets'],row['event_id']))
            return booking_view(c.execute(BOOKING_QUERY+' WHERE b.id=?',(bid,)).fetchone())
