from typing import Literal
from pydantic import BaseModel, Field

class Goal(BaseModel):
    skill: str = Field(min_length=2, max_length=120)
    level: Literal["Beginner", "Intermediate", "Advanced"]
    hours: int = Field(ge=2, le=40)
    weeks: Literal[4, 8, 12]
    style: Literal["Video", "Reading", "Hands-on", "Mixed"]

class Replan(BaseModel):
    goal: Goal
    plan: dict
    from_week: int = Field(ge=1, le=12)
    feedback: str = Field(max_length=500)
