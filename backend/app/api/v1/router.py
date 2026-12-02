"""Root router for version 1 API endpoints."""

from fastapi import APIRouter

from app.api.v1 import auth, chat, health, retrieval, threads

router = APIRouter(prefix="/api/v1")
router.include_router(health.router)
router.include_router(auth.router)
router.include_router(threads.router)
router.include_router(chat.router)
router.include_router(retrieval.router)
