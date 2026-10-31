from fastapi import FastAPI

from app.api.v1.router import api_router


def create_app() -> FastAPI:
    application = FastAPI(
        title="TimeWise PoC API",
        version="0.1.0",
        description="Backend API for the TimeWise Architectural Release PoC.",
    )

    application.include_router(api_router)

    return application


app = create_app()
