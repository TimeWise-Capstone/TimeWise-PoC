from fastapi import FastAPI

from app.api.v1.router import api_router
from app.api.v1.planning_demo import router as planning_demo_router
from app.api.v1.courses import router as courses_router
from app.api.v1.scheduling_inputs import router as scheduling_inputs_router

from app.api.v1.persistent_planning import (
    router as persistent_planning_router,
)

def create_app() -> FastAPI:
    application = FastAPI(
        title="TimeWise PoC API",
        version="0.1.0",
        description="Backend API for the TimeWise Architectural Release PoC.",
    )
    application.include_router(planning_demo_router)
    application.include_router(persistent_planning_router)
    application.include_router(courses_router)
    application.include_router(scheduling_inputs_router)
    application.include_router(api_router)

    return application


app = create_app()
