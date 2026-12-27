from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from backend.database.db import get_db
from backend.core.security import get_current_user
from backend.agent.engine import handle_chat

router = APIRouter(prefix="/api/agent", tags=["Genie AI Agent"])

class AgentChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    confirmation_id: str = ""
    high_value_confirmation_id: str = ""
    user_confirmed: bool = False
    order_id: int | None = None

@router.post("/chat")
def chat_with_genie(
    request: AgentChatRequest,
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):
    try:
        return handle_chat(
            db=db,
            user=user,
            message=request.message,
            confirmation_id=request.confirmation_id,
            high_value_confirmation_id=request.high_value_confirmation_id,
            user_confirmed=request.user_confirmed,
            order_id=request.order_id
        )
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Genie encountered an internal error. Please try again."
        )