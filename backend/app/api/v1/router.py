from fastapi import APIRouter

from app.api.v1.routes import api_chat, collections, health, users

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(collections.router)
api_router.include_router(api_chat.router)
api_router.include_router(users.router)
