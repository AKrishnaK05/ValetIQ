"""Authorized advisory inference and bounded hypothetical optimization."""
from datetime import datetime, timedelta, timezone
from threading import BoundedSemaphore
from time import monotonic
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.core.resources import ADMIN_ROLES, require_assignment, tenant_scope
from app.database.session import get_db
from app.models.enums import ParkingAssignmentStatus, UserRole, ValetAssignmentType
from app.models.operations import ParkingAssignment, ValetSession
from app.models.tenancy import BusinessFacilityLink
from app.models.users import User, ValetStaff
from app.services.optimization_shadow import shadow_recommendations
from machine_learning.inference import predict_demand, predict_departure, predict_retrieval_time
from machine_learning.optimization.parking_optimizer import (
    FacilityPool, VehicleRequest, allocate_greedy_baseline, allocate_mip_optimized,
)
from machine_learning.optimization.valet_dispatcher import (
    RetrievalTask, ValetCandidate, assign_bipartite_optimized, assign_fcfs_baseline,
)
from machine_learning.point_in_time import demand_features

router = APIRouter(tags=["Intelligence"])
SOLVER_SLOTS = BoundedSemaphore(2)
MAX_HISTORICAL_EVENTS = 20000
PREDICTION_OBSERVATIONS = {
    kind: {"available":0,"unavailable":0,"elapsed_ms":0.0}
    for kind in ("demand","eta","departure")
}


def observed(kind, started, result):
    counters = PREDICTION_OBSERVATIONS[kind]
    counters[result["status"]] += 1
    counters["elapsed_ms"] += (monotonic()-started)*1000
    return result


class AdvisoryInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)


class DemandPredictRequest(AdvisoryInput):
    business_id: str | None = Field(default=None,max_length=36)


class RetrievalPredictRequest(AdvisoryInput):
    session_id: str | None = Field(default=None,max_length=36)
    walking_time_sec: int | None = Field(default=None,ge=0,le=14400)
    driving_time_sec: int | None = Field(default=None,ge=0,le=14400)


class ParkingOptItem(AdvisoryInput):
    session_id: str = Field(min_length=1,max_length=64)
    vehicle_size: Literal["COMPACT","STANDARD","LARGE"] = "STANDARD"
    predicted_short_stay_prob: float = Field(default=0.5,ge=0,le=1)


class FacilityOptItem(AdvisoryInput):
    facility_id: str = Field(min_length=1,max_length=64)
    distance_meters: float = Field(ge=0,le=100000)
    hourly_cost: float = Field(ge=0,le=100000)
    capacity: int = Field(ge=0,le=10000)
    current_occupied: int = Field(ge=0,le=10000)
    free_by_size: dict[Literal["COMPACT","STANDARD","LARGE"],int]


class ParkingOptimizeRequest(AdvisoryInput):
    requests: list[ParkingOptItem] = Field(max_length=24)
    facilities: list[FacilityOptItem] = Field(max_length=12)
    compare_baseline: bool = True


class RetrievalTaskItem(AdvisoryInput):
    session_id: str = Field(min_length=1,max_length=64)
    facility_id: str = Field(min_length=1,max_length=64)
    base_fetch_sec: float = Field(default=260,ge=1,le=14400)
    priority_weight: float = Field(default=1,ge=1,le=4)


class ValetCandidateItem(AdvisoryInput):
    valet_id: str = Field(min_length=1,max_length=64)
    current_facility_id: str | None = Field(default=None,max_length=64)
    active_tasks: int = Field(default=0,ge=0,le=3)
    speed_multiplier: float = Field(default=1,ge=0.25,le=4)
    relocation_sec: float = Field(default=140,ge=0,le=14400)


class ValetOptimizeRequest(AdvisoryInput):
    tasks: list[RetrievalTaskItem] = Field(max_length=24)
    valets: list[ValetCandidateItem] = Field(max_length=24)
    compare_baseline: bool = True


async def published_demand(db, business):
    if not business or db.get_bind().dialect.name != "postgresql":
        return None,None
    if not await db.scalar(text("SELECT to_regclass('dw.run')")):
        return None,None
    # Read the committed publication and events in one statement.
    rows = (await db.execute(text("""
        WITH publication AS (
            SELECT max(finished_at) AS as_of FROM dw.run WHERE outcome='published'
        )
        SELECT p.as_of,e.occurred_at,e.ingested_at
        FROM publication p LEFT JOIN dw.fact_event e
          ON e.source='operational' AND e.business_id=CAST(:business AS uuid)
          AND e.event_type='vehicle.requested'
          AND e.occurred_at>p.as_of-interval '169 hours'
          AND e.occurred_at<=p.as_of AND e.ingested_at<=p.as_of
        LIMIT 20001
    """),{"business":business})).all()
    origin = rows[0].as_of
    if origin is None or datetime.now(timezone.utc)-origin>timedelta(minutes=45) or len(rows)>MAX_HISTORICAL_EVENTS:
        return None,origin
    known = [(row.occurred_at,row.ingested_at) for row in rows if row.occurred_at is not None]
    if not any(occurred<=origin-timedelta(hours=1) for occurred,_ in known):
        return None,origin
    return demand_features(origin,known),origin


@router.post("/ml/predict/demand")
async def api_predict_demand(
    payload: DemandPredictRequest, user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    started = monotonic()
    business = tenant_scope(user,payload.business_id or None)
    if business is not None and db.get_bind().dialect.name=="postgresql":
        try:
            business = str(UUID(business))
        except ValueError:
            raise HTTPException(422,detail={"code":"INVALID_BUSINESS_ID"}) from None
    features,origin = await published_demand(db,business)
    return observed("demand",started,{**predict_demand(features),"feature_as_of":origin,"business_id":business})


@router.post("/ml/predict/retrieval-time")
async def api_predict_retrieval_time(
    payload: RetrievalPredictRequest, user: User = Depends(require_roles(*ADMIN_ROLES,UserRole.VALET)),
    db: AsyncSession = Depends(get_db),
):
    started = monotonic()
    if payload.session_id is None:
        hypothetical = predict_retrieval_time(payload.walking_time_sec,payload.driving_time_sec,hypothetical=True)
        return observed("eta",started,hypothetical)
    session = await db.get(ValetSession,payload.session_id)
    if session is None:
        raise HTTPException(404,detail={"code":"SESSION_NOT_FOUND"})
    tenant_scope(user,session.business_id)
    if user.role==UserRole.VALET:
        valet = await db.scalar(select(ValetStaff).where(ValetStaff.user_id==user.user_id))
        await require_assignment(db,session.session_id,valet.valet_id if valet else "",ValetAssignmentType.RETRIEVAL)
    link = await db.scalar(select(BusinessFacilityLink).join(
        ParkingAssignment, ParkingAssignment.facility_id==BusinessFacilityLink.facility_id
    ).where(ParkingAssignment.session_id==session.session_id,ParkingAssignment.status==ParkingAssignmentStatus.OCCUPIED,
            BusinessFacilityLink.business_id==session.business_id,BusinessFacilityLink.is_active.is_(True)).limit(1))
    prediction = predict_retrieval_time(link.walking_time_sec if link else None,link.driving_time_sec if link else None)
    return observed("eta",started,{**prediction,"session_id":session.session_id})


@router.post("/ml/predict/departure")
async def api_predict_departure(
    _: AdvisoryInput, user: User = Depends(require_roles(*ADMIN_ROLES)),
):
    started = monotonic()
    tenant_scope(user)
    return observed("departure",started,predict_departure())


@router.get("/ml/status")
async def api_model_status(user: User = Depends(require_roles(*ADMIN_ROLES))):
    result = {"feature_schema_version":"pit-1","operational_estimators":["operational_rolling_hour","operational_travel_rule"],
              "trained_model_status":"research_only","training_source":"synthetic_research",
              "departure_status":"unavailable","optimizer_mode":"advisory_only"}
    if user.role == UserRole.SUPER_ADMIN:
        result["process_observations"] = {kind:dict(counts) for kind,counts in PREDICTION_OBSERVATIONS.items()}
    return result


@router.get("/optimize/shadow")
async def api_optimization_shadow(
    business_id: str | None = None, user: User = Depends(require_roles(*ADMIN_ROLES)),
    db: AsyncSession = Depends(get_db),
):
    business = tenant_scope(user,business_id)
    if not business:
        raise HTTPException(422,detail={"code":"BUSINESS_REQUIRED"})
    return await shadow_recommendations(db,business)


def ensure_unique(items):
    if len(set(items)) != len(items):
        raise HTTPException(422,detail={"code":"DUPLICATE_OPTIMIZATION_IDENTIFIER"})


def run_solver(function,*args,**kwargs):
    if not SOLVER_SLOTS.acquire(blocking=False):
        raise HTTPException(503,detail={"code":"OPTIMIZER_BUSY"})
    try:
        return function(*args,**kwargs)
    finally:
        SOLVER_SLOTS.release()


@router.post("/optimize/parking-allocation")
def api_optimize_parking(payload: ParkingOptimizeRequest, _: User = Depends(require_roles(*ADMIN_ROLES))):
    ensure_unique([row.session_id for row in payload.requests])
    ensure_unique([row.facility_id for row in payload.facilities])
    if any(not 0<=count<=10000 for row in payload.facilities for count in row.free_by_size.values()):
        raise HTTPException(422,detail={"code":"INVALID_CAPACITY"})
    requests = [VehicleRequest(**row.model_dump()) for row in payload.requests]
    facilities = [FacilityPool(**row.model_dump()) for row in payload.facilities]
    result = {"source":"hypothetical","advisory_only":True,
              "optimized":run_solver(allocate_mip_optimized,requests,facilities,strict=True)}
    if payload.compare_baseline:
        result["baseline"] = allocate_greedy_baseline(requests,facilities,strict=True)
    return result


@router.post("/optimize/valet-assignment")
def api_optimize_valets(payload: ValetOptimizeRequest, _: User = Depends(require_roles(*ADMIN_ROLES))):
    ensure_unique([row.session_id for row in payload.tasks])
    ensure_unique([row.valet_id for row in payload.valets])
    tasks = [RetrievalTask(**row.model_dump()) for row in payload.tasks]
    valets = [ValetCandidate(**row.model_dump()) for row in payload.valets]
    optimized = run_solver(assign_bipartite_optimized,tasks,valets,capacity=3)
    matched = {row["session_id"] for row in optimized["assignments"]}
    result = {"source":"hypothetical","advisory_only":True,"optimized":optimized,
              "unmatched":[task.session_id for task in tasks if task.session_id not in matched]}
    if payload.compare_baseline:
        result["baseline"] = assign_fcfs_baseline(tasks,valets,capacity=3)
    return result
