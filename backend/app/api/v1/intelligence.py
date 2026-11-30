"""ML Prediction & Optimization API Endpoints (/ml/* and /optimize/*)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core.dependencies import assert_business_access, require_roles
from app.models.enums import UserRole
from app.models.users import User
from machine_learning.inference import (
    predict_demand,
    predict_departure,
    predict_retrieval_time,
)
from machine_learning.optimization.parking_optimizer import (
    FacilityPool,
    VehicleRequest,
    allocate_greedy_baseline,
    allocate_mip_optimized,
)
from machine_learning.optimization.valet_dispatcher import (
    RetrievalTask,
    ValetCandidate,
    assign_bipartite_optimized,
    assign_fcfs_baseline,
)

router = APIRouter(tags=["ML & Optimization"])


class DemandPredictRequest(BaseModel):
    business_id: str = ""
    business_type: str = "RESTAURANT"
    hour: int = Field(ge=0, le=23)
    day_of_week: int = Field(ge=1, le=7)
    is_weekend: bool = False
    month: int = Field(default=6, ge=1, le=12)
    weather_condition: str = "CLEAR"
    temp_c: float = 28.0
    precipitation_mm: float = 0.0
    traffic_congestion_index: float = 1.1
    lag_1h: float = 2.0
    lag_24h: float = 2.0
    lag_168h: float = 2.0


class RetrievalPredictRequest(BaseModel):
    distance_meters: int = Field(ge=0, default=450)
    walking_time_sec: int = Field(ge=0, default=320)
    driving_time_sec: int = Field(ge=0, default=100)
    total_valets: int = Field(ge=1, default=5)
    concurrent_retrievals_10m: int = Field(ge=0, default=1)
    retrieval_hour: int = Field(ge=0, le=23, default=20)
    experience_level: str = "MID"
    business_type: str = "RESTAURANT"
    weather_condition: str = "CLEAR"
    traffic_congestion_index: float = 1.15
    temp_c: float = 28.0
    precipitation_mm: float = 0.0
    is_weekend: bool = False


class DeparturePredictRequest(BaseModel):
    business_type: str = "RESTAURANT"
    customer_type: str = "WALK_IN"
    arrival_hour: int = Field(ge=0, le=23, default=19)
    day_of_week: int = Field(ge=1, le=7, default=6)
    elapsed_min: int = Field(ge=0, default=60)


class ParkingOptItem(BaseModel):
    session_id: str
    vehicle_size: str = "STANDARD"
    predicted_short_stay_prob: float = 0.5


class FacilityOptItem(BaseModel):
    facility_id: str
    distance_meters: float
    hourly_cost: float
    capacity: int
    current_occupied: int
    free_by_size: dict[str, int]


class ParkingOptimizeRequest(BaseModel):
    requests: list[ParkingOptItem]
    facilities: list[FacilityOptItem]
    compare_baseline: bool = True


class RetrievalTaskItem(BaseModel):
    session_id: str
    facility_id: str
    base_fetch_sec: float = 260.0
    priority_weight: float = 1.0


class ValetCandidateItem(BaseModel):
    valet_id: str
    current_facility_id: str | None = None
    active_tasks: int = 0
    speed_multiplier: float = 1.0
    relocation_sec: float = 140.0


class ValetOptimizeRequest(BaseModel):
    tasks: list[RetrievalTaskItem]
    valets: list[ValetCandidateItem]
    compare_baseline: bool = True


@router.post("/ml/predict/demand")
async def api_predict_demand(
    payload: DemandPredictRequest,
    user: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN)),
):
    if payload.business_id:
        assert_business_access(user, payload.business_id)
    return predict_demand(payload.model_dump())


@router.post("/ml/predict/retrieval-time")
async def api_predict_retrieval_time(
    payload: RetrievalPredictRequest,
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN, UserRole.VALET)),
):
    return predict_retrieval_time(payload.model_dump())


@router.post("/ml/predict/departure")
async def api_predict_departure(
    payload: DeparturePredictRequest,
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN)),
):
    return predict_departure(payload.model_dump())


@router.post("/optimize/parking-allocation")
async def api_optimize_parking(
    payload: ParkingOptimizeRequest,
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN)),
):
    reqs = [VehicleRequest(**r.model_dump()) for r in payload.requests]
    facs = [FacilityPool(**f.model_dump()) for f in payload.facilities]
    optimized = allocate_mip_optimized(reqs, facs)
    if payload.compare_baseline:
        baseline = allocate_greedy_baseline(reqs, facs)
        return {"optimized": optimized, "baseline": baseline}
    return {"optimized": optimized}


@router.post("/optimize/valet-assignment")
async def api_optimize_valet_assignment(
    payload: ValetOptimizeRequest,
    _: User = Depends(require_roles(UserRole.SUPER_ADMIN, UserRole.BUSINESS_ADMIN)),
):
    tasks = [RetrievalTask(**t.model_dump()) for t in payload.tasks]
    valets = [ValetCandidate(**v.model_dump()) for v in payload.valets]
    optimized = assign_bipartite_optimized(tasks, valets)
    if payload.compare_baseline:
        baseline = assign_fcfs_baseline(tasks, valets)
        return {"optimized": optimized, "baseline": baseline}
    return {"optimized": optimized}
