"""Aggregate v1 routers, analogous to registering Spring controllers."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    auth,
    health,
    interview_questions,
    interview_sessions,
    interview_templates,
    job_positions,
    users,
)

api_router = APIRouter()
api_router.include_router(health.router, tags=["health"])
api_router.include_router(auth.router, tags=["auth"])
api_router.include_router(users.router, tags=["users"])
api_router.include_router(job_positions.router, tags=["job-positions"])
api_router.include_router(interview_questions.router, tags=["interview-questions"])
api_router.include_router(interview_templates.router, tags=["interview-templates"])
api_router.include_router(interview_sessions.router, tags=["interview-sessions"])
