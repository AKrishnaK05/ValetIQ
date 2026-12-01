"""API v1 Router Registry."""

from fastapi import APIRouter

from app.api.v1 import (
    analytics,
    auth,
    businesses,
    customer,
    facilities,
    feedback,
    intelligence,
    platform,
    sessions,
    valets,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(businesses.router)
api_router.include_router(customer.router)
api_router.include_router(facilities.router)
api_router.include_router(sessions.router)
api_router.include_router(valets.router)
api_router.include_router(feedback.router)
api_router.include_router(analytics.router)
api_router.include_router(intelligence.router)
api_router.include_router(platform.router)
