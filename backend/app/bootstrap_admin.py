"""One-time interactive administrator bootstrap. Run from backend directory."""
import getpass, re, sys
from sqlalchemy import select, func
from app.db import SessionLocal
from app.models import User
from app.auth import password_hash

def main():
    email=input('Administrator email: ').strip().lower(); name=input('Full name: ').strip()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email) or len(email)>320: raise SystemExit('Invalid email')
    if not name or len(name)>160: raise SystemExit('Full name is required (max 160 characters)')
    password=getpass.getpass('New password (12+ chars): '); confirm=getpass.getpass('Confirm password: ')
    if password!=confirm: raise SystemExit('Passwords do not match')
    try: encoded=password_hash(password)
    except ValueError as exc: raise SystemExit(str(exc)) from exc
    with SessionLocal.begin() as db:
        if db.scalar(select(func.count()).select_from(User).where(User.role=='ADMIN')): raise SystemExit('An administrator already exists; bootstrap is one-time only.')
        if db.scalar(select(User).where(User.email==email)): raise SystemExit('That email already exists.')
        db.add(User(email=email,full_name=name,password_hash=encoded,role='ADMIN',is_active=True))
    print('Administrator created.')
if __name__=='__main__': main()
