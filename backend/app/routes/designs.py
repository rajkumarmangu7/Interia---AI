"""Design project CRUD REST routes."""

from fastapi import APIRouter, Depends, Response, status
from pymongo.database import Database

from app.database.mongodb import get_database
from app.schemas.auth_schema import UserResponse
from app.schemas.design_schema import (
    DesignCreateRequest,
    DesignListResponse,
    DesignResponse,
    DesignUpdateRequest,
)
from app.services.auth_service import get_current_user
from app.services.design_service import (
    create_design,
    delete_user_design,
    get_user_design,
    list_user_designs,
    update_user_design,
)

router = APIRouter(prefix="/designs", tags=["Designs"])


@router.post(
    "",
    response_model=DesignResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Save a design project",
)
def save_design(
    payload: DesignCreateRequest,
    current_user: UserResponse = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> DesignResponse:
    """Persist a new interior design project for the authenticated user."""
    return create_design(db, current_user.id, payload)


@router.get(
    "",
    response_model=DesignListResponse,
    status_code=status.HTTP_200_OK,
    summary="List all design projects for current user",
)
def get_all_designs(
    current_user: UserResponse = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> DesignListResponse:
    """Retrieve all saved designs belonging strictly to the authenticated user."""
    return list_user_designs(db, current_user.id)


@router.get(
    "/{design_id}",
    response_model=DesignResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a specific design project by ID",
)
def get_design_by_id(
    design_id: str,
    current_user: UserResponse = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> DesignResponse:
    """Retrieve a single design project owned by the authenticated user."""
    return get_user_design(db, design_id, current_user.id)


@router.put(
    "/{design_id}",
    response_model=DesignResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a design project",
)
def update_design(
    design_id: str,
    payload: DesignUpdateRequest,
    current_user: UserResponse = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> DesignResponse:
    """Update fields on an existing design project owned by the authenticated user."""
    return update_user_design(db, design_id, current_user.id, payload)


@router.delete(
    "/{design_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a design project",
)
def delete_design(
    design_id: str,
    current_user: UserResponse = Depends(get_current_user),
    db: Database = Depends(get_database),
) -> Response:
    """Delete a design project owned by the authenticated user."""
    delete_user_design(db, design_id, current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
