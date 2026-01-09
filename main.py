from fastapi import FastAPI
from fastapi import Depends
from pydantic import BaseModel
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Field, SQLModel, create_engine, Session
from typing import Optional, Generator
import os
from dotenv import load_dotenv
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

DATABASE_URL = os.getenv("NEON")
engine = create_engine(DATABASE_URL)

def create_db_and_tables():
    """Create the database and tables."""
    SQLModel.metadata.create_all(engine)

def get_session() -> Generator[Session, None, None]:
    """Get database session"""
    with Session(engine) as session:
        yield session

app = FastAPI()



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

@app.on_event("startup")
def on_startup():
    create_db_and_tables()

# SQL MODEL CLASS
