
"""Demonstration-only planning endpoint for the TimeWise PoC."""

from fastapi import APIRouter

from app.api.v1.planning_schemas import (
    PlanningRequest,
    PlanningResponse,
)
from app.application.planning.planning_service import (
    generate_planning_response,
)


router = APIRouter(
    prefix="/api/v1/demo/planning",
    tags=["Planning Demo"],
)


@router.post(
    "/generate",
    response_model=PlanningResponse,
    summary="Generate an explainable demonstration study plan",
    description=(
        "Processes supplied academic tasks, availability, and "
        "commitments using the deterministic TimeWise planning "
        "engine. This PoC endpoint does not authenticate users, "
        "verify academic intake confirmation, or persist plans."
    ),
)
def generate_demo_plan(
    request: PlanningRequest,
) -> PlanningResponse:
    """Execute the existing M2-M4 planning pipeline."""
    return generate_planning_response(request)
