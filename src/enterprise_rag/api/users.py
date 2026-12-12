# src/enterprise_rag/api/users.py
from fastapi import APIRouter

from enterprise_rag.api.deps import CurrentUser
from enterprise_rag.schemas.users import UserResponse

router = APIRouter()


@router.get("/me", response_model=UserResponse)
def read_me(current_user: CurrentUser):
    """Return the profile of the logged-in user. Needs a valid access token."""
    return current_user
