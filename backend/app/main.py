from app.api.chat import router as chat_router
from app.api.mcp_endpoint import router as mcp_router
from app.api.tracking import router as tracking_router
from app.api.checkout import router as checkout_router
from app.api.cart import router as cart_router
from app.api.restaurant import router as restaurant_router

from fastapi import FastAPI

from app.api.auth import router as auth_router

from app.api.profile import router as profile_router

from app.api.evaluation import router as evaluation_router

from app.api.search import router as search_router

app = FastAPI(
    title="Twiggy Genie",
    description="AI-powered food ordering platform using MCP",
    version="1.0.0"
)


app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(evaluation_router)
app.include_router(search_router)
app.include_router(restaurant_router)
app.include_router(cart_router)
app.include_router(checkout_router)
app.include_router(tracking_router)
app.include_router(mcp_router)
app.include_router(chat_router)


@app.get("/")
def home():

    return {
        "message": "Welcome to Twiggy Genie",
        "version": app.version
    }


@app.get("/health")
def health():

    return {
        "status": "ok"
    }