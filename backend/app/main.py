import os

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.infrastructure.database import DatabaseEngineManager
from app.infrastructure.resource_ranking import ResourceRankingManager
from app.security.oidc_runtime import OIDCVerifierManager

from app.api.v1.router import api_router
from app.api.v1.planning_demo import router as planning_demo_router
from app.api.v1.courses import router as courses_router
from app.api.v1.resources import router as resources_router
from app.api.v1.effort_estimates import router as effort_estimates_router
from app.api.v1.assessments import router as assessments_router
from app.api.v1.syllabus import router as syllabus_router
from app.api.v1.scheduling_inputs import router as scheduling_inputs_router
from app.api.v1.session_reporting import router as session_reporting_router
from app.api.v1.recovery_preview import router as recovery_preview_router
from app.api.v1.study_plan_revisions import router as study_plan_revisions_router

from app.api.v1.persistent_planning import (
    router as persistent_planning_router,
)
from app.api.v1.reminder_preferences import (
    router as reminder_preferences_router,
)
from app.api.v1.analytics import router as analytics_router
from app.api.v1.account import router as account_router

@asynccontextmanager
async def _app_lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Dispose of pooled database connections at process shutdown."""
    try:
        yield
    finally:
        application.state.database_engine_manager.dispose()


def create_app() -> FastAPI:
    application = FastAPI(
        title="TimeWise PoC API",
        version="0.1.0",
        description="Backend API for the TimeWise Architectural Release PoC.",
        lifespan=_app_lifespan,
    )
    application.state.database_engine_manager = DatabaseEngineManager()
    application.state.oidc_verifier_manager = OIDCVerifierManager()
    application.state.resource_ranking_manager = ResourceRankingManager()
    if (
        os.environ.get("TIMEWISE_ENVIRONMENT") == "development"
        and os.environ.get("TIMEWISE_AUTH_MODE") == "local-demo"
    ):
        application.include_router(planning_demo_router)
    application.include_router(account_router)
    application.include_router(persistent_planning_router)
    application.include_router(reminder_preferences_router)
    application.include_router(analytics_router)
    application.include_router(session_reporting_router)
    application.include_router(recovery_preview_router)
    application.include_router(study_plan_revisions_router)
    application.include_router(courses_router)
    application.include_router(resources_router)
    application.include_router(effort_estimates_router)
    application.include_router(assessments_router)
    application.include_router(syllabus_router)
    application.include_router(scheduling_inputs_router)
    application.include_router(api_router)

    return application


app = create_app()
