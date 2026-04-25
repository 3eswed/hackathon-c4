from fastapi import APIRouter

from app.api.v1.endpoints import protocols, questions, search

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(questions.router)
api_router.include_router(search.router)
api_router.include_router(protocols.router)
