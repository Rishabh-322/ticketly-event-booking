from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated
from decimal import Decimal
import os
import secrets
import jwt
from fastapi import FastAPI, Depends, HTTPException, Query, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.staticfiles import StaticFiles
from .database import Database
from .schemas import Login, Register, EventInput, BookInput, SeatsInput, Money
from .security import issue_token, token_user
from .service import TicketService


def create_app(db_path=None, secret=None, admin_email=None, admin_password=None, seed_demo=None):
    db=Database(db_path or os.getenv('DATABASE_PATH','data/tickets.db'))
    secret=secret or os.getenv('JWT_SECRET') or secrets.token_urlsafe(48)
    admin_email=admin_email or os.getenv('ADMIN_EMAIL')
    admin_password=admin_password or os.getenv('ADMIN_PASSWORD')
    seed_demo=seed_demo if seed_demo is not None else os.getenv('SEED_DEMO','false').lower()=='true'
    service=TicketService(db)

    @asynccontextmanager
    async def lifespan(app):
        db.initialize(admin_email,admin_password,seed_demo)
        yield

    app=FastAPI(title='Ticketly API',version='1.0.0',lifespan=lifespan)
    bearer=HTTPBearer(auto_error=False)

    def current_user(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]):
        try:
            if not credentials:
                raise ValueError('Missing token')
            user=service.user(token_user(credentials.credentials,secret))
            if not user:
                raise ValueError('Unknown user')
            return user
        except (jwt.InvalidTokenError,ValueError,TypeError):
            raise HTTPException(401,'Invalid or missing access token',headers={'WWW-Authenticate':'Bearer'})

    def admin(user=Depends(current_user)):
        if user['role']!='admin':
            raise HTTPException(403,'Administrator access required')
        return user

    @app.get('/api/health')
    def health():
        with db.connection() as conn:
            conn.execute('SELECT 1')
        return {'status':'ok'}

    @app.post('/api/auth/register',status_code=201)
    def register(data:Register):
        return service.register(data)

    @app.post('/api/auth/login')
    def login(data:Login):
        user=service.login(data)
        return {'access_token':issue_token(user['id'],secret),'token_type':'bearer','user':user}

    @app.get('/api/events')
    def events(user=Depends(current_user)):
        return service.events()

    @app.get('/api/events/search')
    def search(name:str|None=None,venue:str|None=None,category:str|None=None,date_from:datetime|None=None,date_to:datetime|None=None,min_price:Annotated[Money|None,Query()]=None,max_price:Annotated[Money|None,Query()]=None,user=Depends(current_user)):
        for date in (date_from,date_to):
            if date is not None and date.tzinfo is None:
                raise HTTPException(422,'Search dates must include a timezone')
        return service.events(name,venue,category,date_from,date_to,min_price,max_price)

    @app.post('/api/events',status_code=201)
    def add_event(data:EventInput,user=Depends(admin)):
        return service.save_event(data)

    @app.put('/api/events/{eid}')
    def update_event(eid:int,data:EventInput,user=Depends(admin)):
        return service.save_event(data,eid)

    @app.delete('/api/events/{eid}',status_code=204)
    def delete_event(eid:int,user=Depends(admin)):
        service.delete_event(eid)
        return Response(status_code=204)

    @app.post('/api/events/{eid}/add-seats')
    def add_seats(eid:int,data:SeatsInput,user=Depends(admin)):
        return service.add_seats(eid,data.seats)

    @app.post('/api/events/{eid}/book',status_code=201)
    def book(eid:int,data:BookInput,user=Depends(current_user)):
        return service.book(user['id'],eid,data.tickets)

    @app.get('/api/bookings/me')
    def bookings(user=Depends(current_user)):
        return service.my_bookings(user['id'])

    @app.post('/api/bookings/{bid}/cancel')
    def cancel(bid:int,user=Depends(current_user)):
        return service.cancel(user['id'],bid)

    static=Path(os.getenv('STATIC_DIR','static'))
    if (static/'index.html').is_file():
        app.mount('/',StaticFiles(directory=static,html=True),name='frontend')
    return app


app=create_app()
