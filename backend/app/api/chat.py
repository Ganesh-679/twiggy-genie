import os

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from app.agent.browse import browse, follow_up, restore
from app.agent.discovery import ChatReply
from app.agent.checkout_turn import checkout_turn
from app.agent.order_turn import order_turn
from app.agent.cart_turn import cart_turn, remember_choices
from app.agent.read_only import DEFAULT_MODEL, PlanningError, plan_read
from app.core.dependencies import get_current_user
from app.core.rate_limit import RateLimiter
from app.database.session import get_db
from app.models import User

router = APIRouter(tags=["Genie"])
chat_limit = RateLimiter()
chat_limit.limits = {"/api/chat": 30}


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    context_token: str | None = Field(None, min_length=1, max_length=8192)
    message: str = Field(min_length=1, max_length=2000)


@router.post("/api/chat")
def chat(body: ChatRequest, request: Request, response: Response,
         user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> ChatReply:
    chat_limit.check(request.client.host if request.client else "unknown", "/api/chat")
    response.headers["Cache-Control"] = "no-store"
    user_id = user.id
    # End the authentication read transaction before waiting for the provider.
    db.rollback()
    state = restore(user_id, body.context_token)
    try:
        turn = order_turn(db, user_id, body.message, state, body.context_token)
        if turn is None:
            turn = checkout_turn(db, user_id, body.message, state, body.context_token)
        if turn is None:
            if state and "checkout" in state:
                state.pop("checkout")
            turn = cart_turn(db, user_id, body.message, state, body.context_token)
        if turn is not None:
            db.commit()
            return turn
        plan = follow_up(body.message, state)
        if plan is None:
            key = os.getenv("GROQ_API_KEY")
            if not key:
                raise HTTPException(503, "Chat provider is not configured")
            plan = plan_read(body.message, api_key=key, model=os.getenv("GROQ_MODEL") or DEFAULT_MODEL)
        reply = browse(db, user_id, plan, state, body.context_token)
        return remember_choices(db, user_id, reply, state)
    except PlanningError as exc:
        raise HTTPException(502, str(exc)) from None
    except ValidationError:
        raise HTTPException(502, "Invalid tool response") from None
    except LookupError:
        raise HTTPException(404, "Restaurant not found") from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
