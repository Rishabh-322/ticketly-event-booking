"""SQLite persistence; write transactions serialize inventory mutations."""
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from .security import hash_password

SCHEMA = '''
CREATE TABLE IF NOT EXISTS users (
 id INTEGER PRIMARY KEY, name TEXT NOT NULL, email TEXT NOT NULL UNIQUE,
 password_hash TEXT NOT NULL, role TEXT NOT NULL CHECK(role IN ('user','admin'))
);
CREATE TABLE IF NOT EXISTS events (
 id INTEGER PRIMARY KEY, event_code TEXT NOT NULL UNIQUE, name TEXT NOT NULL,
 venue TEXT NOT NULL, category TEXT NOT NULL, date_time TEXT NOT NULL,
 price_cents INTEGER NOT NULL CHECK(price_cents >= 0),
 seats_available INTEGER NOT NULL CHECK(seats_available >= 0)
);
CREATE TABLE IF NOT EXISTS bookings (
 id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id),
 event_id INTEGER NOT NULL REFERENCES events(id) ON DELETE RESTRICT,
 tickets INTEGER NOT NULL CHECK(tickets > 0), total_cents INTEGER NOT NULL CHECK(total_cents >= 0),
 booked_at TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('confirmed','cancelled'))
);
CREATE INDEX IF NOT EXISTS events_date ON events(date_time);
CREATE INDEX IF NOT EXISTS bookings_user ON bookings(user_id);
CREATE INDEX IF NOT EXISTS bookings_event ON bookings(event_id);
'''


def utc_iso(value):
    return value.astimezone(timezone.utc).isoformat(timespec='microseconds')


def utc_now():
    return utc_iso(datetime.now(timezone.utc))


class Database:
    def __init__(self, path):
        self.path = str(path)

    @contextmanager
    def connection(self, write=False):
        conn = sqlite3.connect(self.path, timeout=15, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA foreign_keys=ON')
        try:
            if write:
                conn.execute('BEGIN IMMEDIATE')
            yield conn
            if write:
                conn.commit()
        except Exception:
            if write:
                conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self, admin_email, admin_password, seed_demo):
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as conn:
            conn.execute('PRAGMA journal_mode=WAL')
            conn.executescript(SCHEMA)
        with self.connection(write=True) as conn:
            if admin_email and admin_password and not conn.execute('SELECT id FROM users WHERE email=?',(admin_email.lower(),)).fetchone():
                conn.execute('INSERT INTO users(name,email,password_hash,role) VALUES(?,?,?,?)', ('Administrator',admin_email.lower(),hash_password(admin_password),'admin'))
            if seed_demo and not conn.execute('SELECT id FROM events LIMIT 1').fetchone():
                rows = [('EV-JAZZ','Midnight Jazz Sessions','The Blue Room, Bengaluru','concert',7,89900,45),('EV-TECH','Future of Technology Summit','Bangalore International Centre','conference',12,149900,120),('EV-SPORT','City Football Finals','Kanteerava Stadium','sports',15,49900,80),('EV-STAGE','Stories Under the Stars','Ranga Shankara','theatre',20,69900,24),('EV-ART','The Makers Market','Cubbon Park','exhibition',25,19900,100),('EV-MUSIC','Indie Sound Festival','Palace Grounds','concert',30,119900,0)]
                for code,name,venue,category,days,price,seats in rows:
                    date=utc_iso((datetime.now(timezone.utc)+timedelta(days=days)).replace(hour=13,minute=30,second=0,microsecond=0))
                    conn.execute('INSERT INTO events(event_code,name,venue,category,date_time,price_cents,seats_available) VALUES(?,?,?,?,?,?,?)',(code,name,venue,category,date,price,seats))
