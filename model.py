from sqlmodel import SQLModel, Field, JSON
from typing import List, Optional

class Task(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: str = Field(foreign_key="users.id")  # Better Auth uses string IDs
    title: str
    description : Optional[str] =Field(default=None)
    completed: bool = False