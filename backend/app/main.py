from fastapi import FastAPI

from app.api.auth import router as auth_router

from app.api.profile import router as profile_router

from app.api.evaluation import router as evaluation_router


app = FastAPI(
    title="Twiggy Genie",
    description="AI-powered food ordering platform using MCP",
    version="1.0.0"
)


app.include_router(auth_router)
app.include_router(profile_router)
app.include_router(evaluation_router)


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