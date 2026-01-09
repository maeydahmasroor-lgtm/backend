# main.py

import os
from dotenv import load_dotenv
from datetime import datetime, timedelta
from typing import Optional, Generator, List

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

SECRET_KEY = os.getenv("SECRET", "super-secret-dev-key-change-later")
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
    description:str
    completed: bool = Field(default=False)
    user_id: int = Field(foreign_key="user.id")

# === SCHEMAS ===
class EmailRequest(BaseModel):
    email: EmailStr

class TokenResponse(BaseModel):
    user: dict
    accessToken: str

class TaskCreate(BaseModel):
    title: str

class TaskUpdate(TaskCreate):
    completed: Optional[bool] = None

class TaskResponse(TaskCreate):
    id: int
    completed: bool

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

# === AUTH ENDPOINTS ===
@router.post("/auth/register", response_model=TokenResponse)
def register(request: EmailRequest, session: Session = Depends(get_session)):
    # Check if exists
    if session.exec(select(User).where(User.email == request.email)).first():
        raise HTTPException(status_code=409, detail="Email already registered")

    user = User(email=request.email, is_active=True)
    session.add(user)
    session.commit()
    session.refresh(user)

    token = create_jwt(user.id, user.email)

    return {
        "user": {"id": user.id, "email": user.email, "name": user.name},
        "accessToken": token
    }

@router.post("/auth/login", response_model=TokenResponse)
def login(request: EmailRequest, session: Session = Depends(get_session)):
    user = session.exec(select(User).where(User.email == request.email)).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    token = create_jwt(user.id, user.email)

    return {
        "user": {"id": user.id, "email": user.email, "name": user.name},
        "accessToken": token
    }

# === TASK ENDPOINTS ===
@router.get("/{user_id}/tasks")
def get_tasks(user_id: int, current_user_id: int = Depends(get_current_user_id), session: Session = Depends(get_session)):
    if user_id != current_user_id:
        raise HTTPException(status_code=403, detail="Forbidden")
    tasks = session.exec(select(Task).where(Task.user_id == user_id)).all()
    return [TaskResponse(id=t.id, title=t.title, sp_constitution=t.sp_constitution, sp_specify=t.sp_specify, sp_plan=t.sp_plan, sp_tasks=t.sp_tasks, sp_implement=t.sp_implement, completed=t.completed) for t in tasks]

@router.post("/{user_id}/tasks")
def create_task(user_id: int, task_data: TaskCreate, current_user_id: int = Depends(get_current_user_id), session: Session = Depends(get_session)):
    if user_id != current_user_id:
        raise HTTPException(status_code=403, detail="Forbidden")
    task = Task(user_id=user_id, **task_data.dict())
    session.add(task)
    session.commit()
    session.refresh(task)
    return TaskResponse(id=task.id, title=task.title, sp_constitution=task.sp_constitution, sp_specify=task.sp_specify, sp_plan=task.sp_plan, sp_tasks=task.sp_tasks, sp_implement=task.sp_implement, completed=task.completed)

@router.get("/{user_id}/tasks/{task_id}")
def get_task(user_id: int, task_id: int, current_user_id: int = Depends(get_current_user_id), session: Session = Depends(get_session)):
    if user_id != current_user_id:
        raise HTTPException(status_code=403, detail="Forbidden")
    task = session.get(Task, task_id)
    if not task or task.user_id != user_id:
        raise HTTPException(status_code=404, detail="Task not found")
    return TaskResponse(id=task.id, title=task.title, sp_constitution=task.sp_constitution, sp_specify=task.sp_specify, sp_plan=task.sp_plan, sp_tasks=task.sp_tasks, sp_implement=task.sp_implement, completed=task.completed)

@router.put("/{user_id}/tasks/{task_id}")
def update_task(user_id: int, task_id: int, updated: TaskUpdate, current_user_id: int = Depends(get_current_user_id), session: Session = Depends(get_session)):
    if user_id != current_user_id:
        raise HTTPException(status_code=403, detail="Forbidden")
    task = session.get(Task, task_id)
    if not task or task.user_id != user_id:
        raise HTTPException(status_code=404, detail="Task not found")
    
    for key, value in updated.dict(exclude_unset=True).items():
        setattr(task, key, value)
    
    session.add(task)
    session.commit()
    session.refresh(task)
    return TaskResponse(id=task.id, title=task.title, sp_constitution=task.sp_constitution, sp_specify=task.sp_specify, sp_plan=task.sp_plan, sp_tasks=task.sp_tasks, sp_implement=task.sp_implement, completed=task.completed)

@router.delete("/{user_id}/tasks/{task_id}")
def delete_task(user_id: int, task_id: int, current_user_id: int = Depends(get_current_user_id), session: Session = Depends(get_session)):
    if user_id != current_user_id:
        raise HTTPException(status_code=403, detail="Forbidden")
    task = session.get(Task, task_id)
    if not task or task.user_id != user_id:
        raise HTTPException(status_code=404, detail="Task not found")
    
    session.delete(task)
    session.commit()
    return {"message": "Deleted"}

@router.patch("/{user_id}/tasks/{task_id}/complete")
def complete_task(user_id: int, task_id: int, current_user_id: int = Depends(get_current_user_id), session: Session = Depends(get_session)):
    if user_id != current_user_id:
        raise HTTPException(status_code=403, detail="Forbidden")
    task = session.get(Task, task_id)
    if not task or task.user_id != user_id:
        raise HTTPException(status_code=404, detail="Task not found")
    
    task.completed = True
    session.add(task)
    session.commit()
    session.refresh(task)
    return TaskResponse(id=task.id, title=task.title, sp_constitution=task.sp_constitution, sp_specify=task.sp_specify, sp_plan=task.sp_plan, sp_tasks=task.sp_tasks, sp_implement=task.sp_implement, completed=task.completed)

app.include_router(router)

@app.on_event("startup")
def on_startup():
    create_db_and_tables()

# Run: uvicorn main:app --reload