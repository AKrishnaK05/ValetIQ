"""Baseline Intelligent Valet Assignment Engine (Phase 3 Nearest & Least-Loaded)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.middleware import metrics
from app.core.resources import active_assignment
from app.models.enums import (
    ValetAssignmentStatus,
    ValetAssignmentType,
    ValetAvailability,
)
from app.models.operations import ValetAssignment
from app.models.tenancy import Business, BusinessFacilityLink
from app.models.users import User, ValetStaff


async def assign_best_valet(
    db: AsyncSession,
    *,
    session_id: str,
    business_id: str,
    assignment_type: ValetAssignmentType,
    target_facility_id: str | None = None,
    exclude_valet_ids: set[str] | None = None,
) -> tuple[ValetAssignment, ValetStaff, int] | None:
    """
    Assign the best available valet minimizing workload imbalance and travel ETA.
    Returns None if no valet is currently on duty (request stays in queue).
    """
    exclude_valet_ids = exclude_valet_ids or set()
    existing = await active_assignment(db, session_id, assignment_type)
    if existing is not None:
        return None
    stmt = select(ValetStaff).join(User, User.user_id == ValetStaff.user_id).where(
        ValetStaff.business_id == business_id,
        User.business_id == business_id,
        User.is_active.is_(True),
        User.role == "VALET",
        ValetStaff.active_assignment_count < get_settings().VALET_MAX_ACTIVE_ASSIGNMENTS,
        ValetStaff.availability_status.in_(
            [
                ValetAvailability.AVAILABLE,
                ValetAvailability.BUSY_COLLECTION,
                ValetAvailability.BUSY_RETRIEVAL,
            ]
        ),
    ).order_by(ValetStaff.valet_id).with_for_update().execution_options(populate_existing=True)
    valets = [v for v in (await db.execute(stmt)).scalars().all() if v.valet_id not in exclude_valet_ids]
    if not valets:
        return None

    # Facility link travel estimate if retrieving from a specific facility
    base_eta_sec = 240
    link_obj = None
    if target_facility_id:
        link_stmt = select(BusinessFacilityLink).where(
            BusinessFacilityLink.business_id == business_id,
            BusinessFacilityLink.facility_id == target_facility_id,
        )
        link_obj = (await db.execute(link_stmt)).scalar_one_or_none()
        if link_obj:
            base_eta_sec = int(round(link_obj.walking_time_sec * 0.75 + link_obj.driving_time_sec + 45))

    def _score(v: ValetStaff) -> tuple:
        not_idle = 0 if v.availability_status == ValetAvailability.AVAILABLE else 1
        not_at_fac = 0 if (target_facility_id and v.current_facility_id == target_facility_id) else 1
        return (
            not_idle,
            v.active_assignment_count,
            not_at_fac,
            float(v.avg_retrieval_seconds),
        )

    chosen = min(valets, key=_score)
    eta_sec = int(round(base_eta_sec + chosen.active_assignment_count * 120))
    method = "NEAREST_LEAST_LOADED"

    settings = get_settings()
    if settings.ML_ENABLED and assignment_type == ValetAssignmentType.RETRIEVAL and link_obj is not None:
        try:
            biz = (await db.execute(select(Business).where(Business.business_id == business_id))).scalar_one_or_none()
            from machine_learning.inference import predict_retrieval_time

            now = datetime.now(timezone.utc)
            pred = await asyncio.wait_for(
                asyncio.to_thread(
                    predict_retrieval_time,
                    {
                        "distance_meters": link_obj.distance_meters,
                        "walking_time_sec": link_obj.walking_time_sec,
                        "driving_time_sec": link_obj.driving_time_sec,
                        "total_valets": len(valets),
                        "concurrent_retrievals_10m": sum(v.active_assignment_count for v in valets),
                        "retrieval_hour": now.hour,
                        "experience_level": chosen.experience_level,
                        "business_type": biz.business_type.value if biz else "RESTAURANT",
                        "is_weekend": int(now.weekday() in (4, 5, 6)),
                    },
                ),
                timeout=settings.ML_INFERENCE_TIMEOUT_MS / 1000.0,
            )
            if pred.get("model_source") != "deterministic_fallback":
                eta_sec = int(round(float(pred["estimated_minutes"]) * 60.0))
                method = "ML_ETA_DISPATCH"
        except Exception:
            metrics.ml_fallbacks += 1

    chosen.active_assignment_count += 1
    chosen.availability_status = (
        ValetAvailability.BUSY_COLLECTION
        if assignment_type == ValetAssignmentType.COLLECTION
        else ValetAvailability.BUSY_RETRIEVAL
    )
    # Activate GPS tracking only while valet has an active pickup/retrieval trip
    chosen.gps_tracking_active = True

    assignment = ValetAssignment(
        session_id=session_id,
        valet_id=chosen.valet_id,
        assignment_type=assignment_type,
        assignment_method=method,
        status=ValetAssignmentStatus.ASSIGNED,
        assigned_at=datetime.now(timezone.utc),
        estimated_duration_sec=eta_sec,
    )
    db.add(assignment)
    await db.flush()
    return assignment, chosen, eta_sec
