"""Authenticated FA4 endpoints: Request Learning Resources."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.v1.auth import get_current_student_id
from app.api.v1.persistent_planning import get_db_session
from app.api.v1.resource_schemas import (
    FeedbackRequestBody,
    FeedbackResponse,
    RecommendationRequestBody,
    RecommendationResponse,
    RecommendationResultResponse,
    ResourceResponse,
)
from app.application.resources.errors import (
    ResourceNotFoundError,
    StudyContextNotFoundError,
)
from app.application.resources.ranking import RankingStrategy
from app.application.resources.recommend_resources import RecommendResources
from app.application.resources.record_feedback import RecordResourceFeedback
from app.domain.resources.recommendation import (
    Recommendation,
    RecommendationRequest,
)
from app.domain.resources.resource_feedback import ResourceFeedback
from app.infrastructure.models.student import StudentRecord
from app.infrastructure.repositories.resource_catalog import (
    SqlAlchemyResourceCatalog,
)
from app.infrastructure.repositories.resource_feedback_repository import (
    SqlAlchemyResourceFeedbackRepository,
)
from app.infrastructure.repositories.study_context_reader import (
    SqlAlchemyStudyContextReader,
)


router = APIRouter(
    prefix="/api/v1/resources",
    tags=["Resources"],
)


def get_ranking_strategy(request: Request) -> RankingStrategy:
    """The process-wide ranking strategy (hybrid or keyword)."""

    return request.app.state.resource_ranking_manager.get_strategy()


def _recommendation_response(item: Recommendation) -> RecommendationResponse:
    resource = item.resource

    return RecommendationResponse(
        resource=ResourceResponse(
            id=resource.id,
            title=resource.title,
            url=resource.url,
            provider=resource.provider,
            format=resource.format,
            topics=list(resource.topics),
            description=resource.description,
            difficulty=resource.difficulty,
        ),
        score=item.score,
        reasons=list(item.reasons),
        is_fallback=item.is_fallback,
    )


def _feedback_response(feedback: ResourceFeedback) -> FeedbackResponse:
    return FeedbackResponse(
        id=feedback.id,
        resource_id=feedback.resource_id,
        helpful=feedback.helpful,
        topic=feedback.topic,
        comment=feedback.comment,
        recorded_at=feedback.recorded_at,
    )


@router.post(
    "/recommendations",
    response_model=RecommendationResultResponse,
)
def request_recommendations(
    body: RecommendationRequestBody,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
    strategy: Annotated[RankingStrategy, Depends(get_ranking_strategy)],
) -> RecommendationResultResponse:
    """Rank catalog resources for the authenticated student's topic."""

    try:
        request = RecommendationRequest(
            topic=body.topic,
            course_id=body.course_id,
            task_id=body.task_id,
            difficulty=body.difficulty,
            preferred_format=body.preferred_format,
            notes=body.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    use_case = RecommendResources(
        catalog=SqlAlchemyResourceCatalog(session),
        context_reader=SqlAlchemyStudyContextReader(session),
        strategy=strategy,
    )

    try:
        result = use_case.recommend(student_id, request)
    except StudyContextNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    return RecommendationResultResponse(
        topic=result.topic,
        fallback_used=result.fallback_used,
        recommendations=[
            _recommendation_response(item)
            for item in result.recommendations
        ],
    )


@router.post(
    "/feedback",
    response_model=FeedbackResponse,
)
def record_feedback(
    body: FeedbackRequestBody,
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> FeedbackResponse:
    """Save or update the student's feedback on one resource."""

    with session.begin():
        if session.get(StudentRecord, student_id) is None:
            raise HTTPException(
                status_code=404,
                detail="Student record not found.",
            )

        use_case = RecordResourceFeedback(
            catalog=SqlAlchemyResourceCatalog(session),
            repository=SqlAlchemyResourceFeedbackRepository(session),
        )

        try:
            saved = use_case.record(
                student_id,
                body.resource_id,
                body.helpful,
                body.topic,
                body.comment,
            )
        except ResourceNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

    # The transaction has committed before returning.
    return _feedback_response(saved)


@router.get(
    "/feedback",
    response_model=list[FeedbackResponse],
)
def list_feedback(
    student_id: Annotated[UUID, Depends(get_current_student_id)],
    session: Annotated[Session, Depends(get_db_session)],
) -> list[FeedbackResponse]:
    """List only the authenticated student's saved feedback."""

    repository = SqlAlchemyResourceFeedbackRepository(session)

    return [
        _feedback_response(feedback)
        for feedback in repository.list_for_student(student_id)
    ]
