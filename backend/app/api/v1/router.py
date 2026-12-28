"""Aggregate v1 routers, analogous to registering Spring controllers."""

from fastapi import APIRouter

from app.api.v1.endpoints import (
    auth,
    candidate_comparison,
    health,
    interview_evaluations,
    interview_plans,
    interview_questions,
    interview_sessions,
    interview_templates,
    interview_turns,
    job_catalog,
    job_positions,
    prompt_templates,
    rag,
    resume_profiles,
    resumes,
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
api_router.include_router(job_catalog.router, tags=["job-catalog"])
api_router.include_router(resumes.router, tags=["resumes"])
api_router.include_router(resume_profiles.router, tags=["resume-profiles"])
api_router.include_router(prompt_templates.router, tags=["prompt-templates"])
api_router.include_router(interview_plans.router, tags=["interview-plans"])
api_router.include_router(interview_turns.router, tags=["interview-turns"])
api_router.include_router(interview_evaluations.router, tags=["interview-evaluations"])
api_router.include_router(rag.router, tags=["rag"])
api_router.include_router(candidate_comparison.router, tags=["candidate-comparison"])
