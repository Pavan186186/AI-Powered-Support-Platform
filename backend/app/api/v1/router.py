"""Root API v1 router aggregating domain routers."""

from fastapi import APIRouter

from app.api.v1 import health, knowledge_base

api_v1_router = APIRouter()
api_v1_router.include_router(health.router)
api_v1_router.include_router(knowledge_base.router)
