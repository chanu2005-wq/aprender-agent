"""Pydantic schemas and plan validation for Aprender.

Only links that come back from the YouTube search tool are accepted as
resources; anything the model invents is dropped (problem 1).
The model's JSON is validated for shape, types and week count (problem 2).
"""

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

YOUTUBE_WATCH_PREFIX = "https://www.youtube.com/watch?v="


def is_youtube_watch_url(url: str) -> bool:
    """True only for links the search tool could have produced."""
    return isinstance(url, str) and url.startswith(YOUTUBE_WATCH_PREFIX)


class Goal(BaseModel):
    skill: str = Field(min_length=2, max_length=120)
    level: Literal["Beginner", "Intermediate", "Advanced"]
    hours: int = Field(ge=2, le=40)
    weeks: Literal[4, 8, 12]
    style: Literal["Video", "Reading", "Hands-on", "Mixed"]


# ---------------------------------------------------------------------------
# What the model is asked to return. Note: it returns `resource_ids`
# (YouTube video ids), never full resource objects with links.
# ---------------------------------------------------------------------------
class RawWeek(BaseModel):
    theme: str
    objective: str
    hours: float = Field(ge=0)
    resource_ids: list[str] = Field(default_factory=list)
    why: str
    tasks: list[str] = Field(default_factory=list)
    practice: str


class RawPlan(BaseModel):
    weeks: list[RawWeek]
    changes: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# What is actually sent to the browser: every resource link is a real
# youtube.com/watch?v=... URL returned by the search tool.
# ---------------------------------------------------------------------------
class Resource(BaseModel):
    id: str
    title: str
    source: str
    minutes: int = Field(ge=0)
    url: str

    @field_validator("url")
    @classmethod
    def _url_must_be_youtube_watch(cls, v: str) -> str:
        if not is_youtube_watch_url(v):
            raise ValueError("resource url must be https://www.youtube.com/watch?v=...")
        return v


class Week(BaseModel):
    theme: str
    objective: str
    hours: float
    resources: list[Resource] = Field(default_factory=list)
    why: str
    tasks: list[str] = Field(default_factory=list)
    practice: str


class Plan(BaseModel):
    weeks: list[Week]
    changes: list[str] = Field(default_factory=list)


class ReplanRequest(BaseModel):
    goal: Goal
    plan: Plan
    from_week: int = Field(ge=1, le=12)
    feedback: str = Field(max_length=500)

    @model_validator(mode="after")
    def check_week_count(self):
        if len(self.plan.weeks) != self.goal.weeks:
            raise ValueError("Saved plan must match the goal's week count")
        if self.from_week > self.goal.weeks:
            raise ValueError("from_week exceeds the goal's week count")
        return self


def validate_plan_shape(raw: dict, goal: Goal, expected_weeks: int | None = None) -> RawPlan:
    """Validate the model's JSON against the raw schema and week count.

    Raises ValueError on missing fields, bad types or wrong week count
    (problems 2 and wrong-week-count).
    """
    plan = RawPlan.model_validate(raw)  # raises ValidationError on bad shape
    expected = expected_weeks if expected_weeks is not None else goal.weeks
    if len(plan.weeks) != expected:
        raise ValueError(
            f"plan has {len(plan.weeks)} weeks, expected {expected}"
        )
    return plan


def validate_plan_urls(plan_dict: dict) -> None:
    """Replan helper: every resource link in a browser-supplied plan must be a
    youtube watch link (problem 1, replan side). Raises ValueError otherwise."""
    for week in plan_dict.get("weeks", []):
        for res in week.get("resources", []):
            url = res.get("url", "")
            if not is_youtube_watch_url(url):
                raise ValueError(
                    f"unsafe or invented resource link: {url!r}"
                )
