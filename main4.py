# main.py - EXACT ENDPOINTS as requested

import os
from dotenv import load_dotenv
from datetime import datetime, timedelta
from typing import Optional, Generator, List

from fastapi import FastAPI, Depends, HTTPException, status, APIRouter, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr

from sqlmodel import Field, SQLModel, create_engine, Session, select

from jose import jwt
from fastapi import Header
from typing import Optional
from jose import JWTError
load_dotenv()

# === CONFIG ===
DATABASE_URL = os.getenv("NEON", "sqlite:///./dev.db")  # Fallback to SQLite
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

from fastapi import Header
from typing import Optional
from jose import JWTError  # Make sure you have this import

async def get_current_user_id(authorization: Optional[str] = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid token")
    
    token = authorization.split(" ")[1]
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("user_id")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid token payload")
        return int(user_id)
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
# === APP ===
app = FastAPI(title="Spec-Driven Task API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

router = APIRouter(prefix="/api")

# === AUTH ===
@router.post("/auth/register")
async def register(request: EmailRequest, session: Session = Depends(get_session)):
    if session.exec(select(User).where(User.email == request.email)).first():
        raise HTTPException(status_code=409, detail="Email already registered")
    
    user = User(email=request.email)
    session.add(user)
    session.commit()
    session.refresh(user)
    
    return {
        "user": {"id": user.id, "email": user.email},
        "accessToken": create_jwt(user.id, user.email)
    }

@router.post("/auth/login")
async def login(request: EmailRequest, session: Session = Depends(get_session)):
    user = session.exec(select(User).where(User.email == request.email)).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    return {
        "user": {"id": user.id, "email": user.email},
        "accessToken": create_jwt(user.id, user.email)
    }

# === EXACT TASK ENDPOINTS YOU REQUESTED ===
@router.get("/{user_id}/tasks")
async def get_all_tasks(
    user_id: int, 
    current_user: int = Depends(get_current_user_id), 
    session: Session = Depends(get_session)
):
    if user_id != current_user:
        raise HTTPException(status_code=403, detail="Forbidden")
    tasks = session.exec(select(Task).where(Task.user_id == user_id)).all()
    return tasks

@router.post("/{user_id}/tasks")
async def create_task(
    user_id: int, 
    task: TaskCreate,
    current_user: int = Depends(get_current_user_id), 
    session: Session = Depends(get_session)
):
    if user_id != current_user:
        raise HTTPException(status_code=403, detail="Forbidden")
    
    db_task = Task(**task.dict(), user_id=user_id)
    session.add(db_task)
    session.commit()
    session.refresh(db_task)
    return db_task

@router.get("/{user_id}/task/{task_id}")
async def get_single_task(
    user_id: int, 
    task_id: int,
    current_user: int = Depends(get_current_user_id), 
    session: Session = Depends(get_session)
):
    if user_id != current_user:
        raise HTTPException(status_code=403, detail="Forbidden")
    
    task = session.get(Task, task_id)
    if not task or task.user_id != user_id:
        raise HTTPException(status_code=404, detail="Task not found")
    return task

@router.put("/{user_id}/task/{task_id}")
async def update_task(
    user_id: int, 
    task_id: int,
    task: TaskCreate,
    current_user: int = Depends(get_current_user_id), 
    session: Session = Depends(get_session)
):
    if user_id != current_user:
        raise HTTPException(status_code=403, detail="Forbidden")
    
    db_task = session.get(Task, task_id)
    if not db_task or db_task.user_id != user_id:
        raise HTTPException(status_code=404, detail="Task not found")
    
    for key, value in task.dict(exclude_unset=True).items():
        setattr(db_task, key, value)
    
    session.commit()
    session.refresh(db_task)
    return db_task

@router.delete("/{user_id}/task/{task_id}")
async def delete_task(
    user_id: int, 
    task_id: int,
    current_user: int = Depends(get_current_user_id), 
    session: Session = Depends(get_session)
):
    if user_id != current_user:
        raise HTTPException(status_code=403, detail="Forbidden")
    
    task = session.get(Task, task_id)
    if not task or task.user_id != user_id:
        raise HTTPException(status_code=404, detail="Task not found")
    
    session.delete(task)
    session.commit()
    return {"message": "Task deleted"}

@router.patch("/{user_id}/task/{task_id}/complete")
async def complete_task(
    user_id: int, 
    task_id: int,
    current_user: int = Depends(get_current_user_id), 
    session: Session = Depends(get_session)
):
    if user_id != current_user:
        raise HTTPException(status_code=403, detail="Forbidden")
    
    task = session.get(Task, task_id)
    if not task or task.user_id != user_id:
        raise HTTPException(status_code=404, detail="Task not found")
    
    task.completed = True
    session.commit()
    session.refresh(task)
    return task

app.include_router(router)
app.on_event("startup")(create_db_and_tables())

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)