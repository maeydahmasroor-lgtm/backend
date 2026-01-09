# main.py

import os
from dotenv import load_dotenv
from datetime import datetime, timedelta
from typing import Optional, Generator

from fastapi import FastAPI, Depends, HTTPException, status, APIRouter
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr

from sqlmodel import Field, SQLModel, create_engine, Session, select

from jose import jwt

load_dotenv()

# === CONFIG ===
DATABASE_URL = os.getenv("NEON")  # e.g., postgresql+psycopg2://user:pass@host/dbname?sslmode=require
if not DATABASE_URL:
    raise ValueError("NEON environment variable is missing")

SECRET_KEY = os.getenv("JWT_SECRET", "super-secret-dev-key-change-later")
ALGORITHM = "HS256"
TOKEN_EXPIRE_HOURS = 24

engine = create_engine(DATABASE_URL, echo=False)

# === DATABASE ===
def create_db_and_tables():
    SQLModel.metadata.create_all(engine)

def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session

# === MODELS ===
class User(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    email: str = Field(index=True, unique=True)
    name: Optional[str] = None
    is_active: bool = True

class Task(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    description: str
    completed: bool = Field(default=False)
    user_id: int = Field(foreign_key="user.id")

# === SCHEMAS ===
class EmailRequest(BaseModel):
    email: EmailStr

class TokenResponse(BaseModel):
    user: dict
    accessToken: str

# === JWT ===
def create_jwt(user_id: int, email: str) -> str:
    expire = datetime.utcnow() + timedelta(hours=TOKEN_EXPIRE_HOURS)
    payload = {
        "user_id": user_id,
        "email": email,
        "iat": int(datetime.utcnow().timestamp()),
        "exp": int(expire.timestamp())
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)

def get_current_user_id(authorization: str = Depends(lambda: None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing token")
    token = authorization.split(" ")[1]
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("user_id")
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid token")
        return user_id
    except:
        raise HTTPException(status_code=401, detail="Invalid token")

# === APP ===
app = FastAPI(title="Email-Only Task App")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

router = APIRouter(prefix="/api")

# === EMAIL-ONLY AUTH ===
@router.post("/auth/login", response_model=TokenResponse)
def login_or_register(request: EmailRequest, session: Session = Depends(get_session)):
    # Find or create user
    user = session.exec(select(User).where(User.email == request.email)).first()
    
    if not user:
        # Auto-register new email
        user = User(email=request.email, is_active=True)
        session.add(user)
        session.commit()
        session.refresh(user)
    
    # Generate token
    token = create_jwt(user.id, user.email)
    
    return {
        "user": {"id": user.id, "email": user.email, "name": user.name},
        "accessToken": token
    }

# === TASKS (protected by user_id from JWT) ===
@router.get("/tasks")
def get_tasks(current_user_id: int = Depends(get_current_user_id), session: Session = Depends(get_session)):
    tasks = session.exec(select(Task).where(Task.user_id == current_user_id)).all()
    return tasks

@router.post("/tasks")
def create_task(task: Task, current_user_id: int = Depends(get_current_user_id), session: Session = Depends(get_session)):
    new_task = Task(**task.dict(), user_id=current_user_id)
    session.add(new_task)
    session.commit()
    session.refresh(new_task)
    return new_task

@router.put("/tasks/{task_id}")
def update_task(task_id: int, updated: Task, current_user_id: int = Depends(get_current_user_id), session: Session = Depends(get_session)):
    task = session.get(Task, task_id)
    if not task or task.user_id != current_user_id:
        raise HTTPException(status_code=404, detail="Task not found")
    
    for key, value in updated.dict(exclude_unset=True).items():
        if key not in ["id", "user_id"]:
            setattr(task, key, value)
    
    session.add(task)
    session.commit()
    session.refresh(task)
    return task

@router.delete("/tasks/{task_id}")
def delete_task(task_id: int, current_user_id: int = Depends(get_current_user_id), session: Session = Depends(get_session)):
    task = session.get(Task, task_id)
    if not task or task.user_id != current_user_id:
        raise HTTPException(status_code=404, detail="Task not found")
    
    session.delete(task)
    session.commit()
    return {"message": "Deleted"}

app.include_router(router)

@app.on_event("startup")
def on_startup():
    create_db_and_tables()

# Run: uvicorn main:app --reload