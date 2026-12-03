"""Tenant-authorized analytical reads from the published PostgreSQL warehouse."""
from datetime import date, datetime, timedelta, timezone
import os
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import require_roles
from app.core.resources import ADMIN_ROLES, tenant_scope
from app.database.session import AsyncSessionLocal
from app.models.enums import UserRole
from app.models.users import User

router = APIRouter()


async def get_analytical_db():
    async with AsyncSessionLocal() as db:
        if db.get_bind().dialect.name == "postgresql" and os.environ.get("WAREHOUSE_ENABLED", "").lower() == "true":
            await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
        yield db


async def warehouse_status(db):
    if os.environ.get("WAREHOUSE_ENABLED", "").lower() != "true":
        return {"status": "not_configured"}
    if db.get_bind().dialect.name != "postgresql" or not await db.scalar(text("SELECT to_regclass('dw.run')")):
        return {"status": "unavailable"}
    latest = (await db.execute(text("""
        SELECT run_id,finished_at,outcome,quality,error_type FROM dw.run
        ORDER BY started_at DESC,run_id DESC LIMIT 1
    """))).mappings().first()
    published = (await db.execute(text("""
        SELECT run_id,finished_at FROM dw.run WHERE outcome='published'
        ORDER BY finished_at DESC LIMIT 1
    """))).mappings().first()
    if not published:
        state = "unavailable"
    elif (latest["outcome"] == "failed" or
          datetime.now(timezone.utc) - published["finished_at"] > timedelta(minutes=45) or
          any(check["count"] for check in (latest["quality"] or {}).get("checks", {}).values())):
        state = "degraded"
    else:
        state = "healthy"
    return {"status": state, "published": dict(published) if published else None,
            "last_run": dict(latest) if latest else None}


async def require_publication(db):
    status = await warehouse_status(db)
    published = status.get("published")
    if not published:
        raise HTTPException(503, detail={"code": "ANALYTICS_UNAVAILABLE", "message": "No warehouse publication is available"})
    return {"published_at": published["finished_at"], "quality_status": status["status"]}


def scoped_filter(user, business_id, facility_id, start_date, end_date):
    today = datetime.now(timezone.utc).date()
    finish = end_date or (today + timedelta(days=1))
    start = start_date or max(date.min, finish - timedelta(days=min(30, (finish-date.min).days)))
    if not 0 < (finish-start).days <= 366:
        raise HTTPException(422, detail={"code": "INVALID_ANALYTICS_WINDOW", "message": "Use a UTC date window of 1 to 366 days"})
    business = tenant_scope(user, str(business_id) if business_id else None)
    params = {"start": datetime.combine(start, datetime.min.time(), timezone.utc),
              "end": datetime.combine(finish, datetime.min.time(), timezone.utc)}
    filters = []
    if business is not None:
        params["business_id"] = UUID(business)
        filters.append("business_id=:business_id")
    if facility_id is not None:
        params["facility_id"] = facility_id
        filters.append("facility_id=:facility_id")
    return params, " AND ".join(filters) or "true"


@router.get("/warehouse")
async def warehouse_analytics(
    start_date: date | None = None, end_date: date | None = None,
    business_id: UUID | None = None, facility_id: UUID | None = None,
    source: Literal["operational", "synthetic"] = "operational",
    user: User = Depends(require_roles(*ADMIN_ROLES)), db: AsyncSession = Depends(get_analytical_db),
):
    if source == "synthetic" and user.role != UserRole.SUPER_ADMIN:
        raise HTTPException(403, detail={"code": "SOURCE_FORBIDDEN", "message": "Synthetic analytics require platform administrator access"})
    params, scope = scoped_filter(user,business_id,facility_id,start_date,end_date)
    metadata = await require_publication(db)
    params["source"] = source

    async def query(statement):
        return [dict(row) for row in (await db.execute(text(statement), params)).mappings()]

    arrivals = await query(f"""
        SELECT date_trunc('hour',requested_at,'UTC') AS period,
               count(*) AS sessions, count(*) FILTER (WHERE outcome='completed') AS completed,
               count(*) FILTER (WHERE outcome='cancelled') AS cancelled
        FROM dw.session_metrics
        WHERE {scope} AND source=:source AND requested_at>=:start AND requested_at<:end
        GROUP BY 1 ORDER BY 1
    """)
    retrieval = (await query(f"""
        SELECT count(*) AS demand,count(retrieval_seconds) AS eligible,
            count(*) FILTER (WHERE ready_at IS NULL AND outcome='active') AS outstanding,
            avg(retrieval_seconds) AS mean_seconds,
            percentile_cont(0.5) WITHIN GROUP (ORDER BY retrieval_seconds) AS median_seconds,
            percentile_cont(0.9) WITHIN GROUP (ORDER BY retrieval_seconds) AS p90_seconds,
            percentile_cont(0.95) WITHIN GROUP (ORDER BY retrieval_seconds) AS p95_seconds,
            count(*) FILTER (WHERE retrieval_seconds>retrieval_sla_seconds) AS delayed,
            count(*) FILTER (WHERE retrieval_seconds<=retrieval_sla_seconds)::numeric
                /nullif(count(retrieval_seconds),0) AS sla_compliance
        FROM dw.session_metrics WHERE {scope} AND source=:source
            AND retrieval_requested_at>=:start AND retrieval_requested_at<:end
    """))[0]
    retrieval_daily = await query(f"""
        SELECT retrieval_date AS date,sum(requests)::bigint AS demand,sum(eligible)::bigint AS eligible,
            sum(within_sla)/nullif(sum(eligible),0) AS sla_compliance,sum(delayed)::bigint AS delayed
        FROM dw.daily_retrieval WHERE {scope} AND source=:source
            AND retrieval_date>=CAST(CAST(:start AS timestamptz) AT TIME ZONE 'UTC' AS date)
            AND retrieval_date<CAST(CAST(:end AS timestamptz) AT TIME ZONE 'UTC' AS date)
        GROUP BY retrieval_date ORDER BY retrieval_date
    """)
    workforce = staffing = reviews = reviews_daily = parking = network_capacity = None
    if source == "operational":
        workforce = await query(f"""
            SELECT task_type,count(*) AS assigned,count(completed_at) AS completed,
                avg(extract(epoch FROM completed_at-started_at)) AS mean_task_seconds
            FROM (
                SELECT a.*,s.facility_id FROM dw.fact_workforce a
                JOIN dw.fact_session s USING(source,session_id,business_id)
            ) tasks WHERE {scope} AND assigned_at>=:start AND assigned_at<:end GROUP BY task_type ORDER BY task_type
        """)
        if facility_id is None:
            staffing = await query(f"""
                SELECT availability,count(*) AS staff_count FROM dw.dim_staff
                WHERE {scope} GROUP BY availability ORDER BY availability
            """)
        reviews = (await query(f"""
            SELECT count(*) AS review_count,avg(overall_rating) AS overall,
                avg(waiting_time_rating) AS waiting_time,avg(staff_behavior_rating) AS staff_behavior,
                avg(vehicle_handling_rating) AS vehicle_handling,avg(communication_rating) AS communication
            FROM dw.review_metrics WHERE {scope} AND reviewed_at>=:start AND reviewed_at<:end
        """))[0]
        reviews_daily = await query(f"""
            SELECT review_date AS date,count(*) AS review_count,avg(overall_rating) AS overall
            FROM dw.review_metrics WHERE {scope} AND reviewed_at>=:start AND reviewed_at<:end
            GROUP BY review_date ORDER BY review_date
        """)
        parking = await query(f"""
            SELECT facility_id,count(*) AS assignments,
                sum(extract(epoch FROM (least(released_at,:end,statement_timestamp())-greatest(parked_at,:start))))
                    FILTER (WHERE least(released_at,:end,statement_timestamp())>greatest(parked_at,:start)
                                  AND parked_at IS NOT NULL)
                    AS observed_occupied_space_seconds
            FROM dw.parking_intervals WHERE {scope} AND assigned_at<:end
                AND coalesce(released_at,:end)>:start GROUP BY facility_id ORDER BY facility_id
        """)
        if user.role == UserRole.SUPER_ADMIN and "business_id" not in params:
            network_capacity = await query(f"""
                SELECT DISTINCT ON (facility_id) * FROM dw.capacity_metrics
                WHERE {scope} AND observed_at>=:start AND observed_at<:end
                ORDER BY facility_id,observed_at DESC
            """)
    return {"source": source, "business_id": params.get("business_id"), "facility_id": facility_id,
            "start_at": params["start"], "end_at": params["end"], **metadata,
            "arrivals_hourly": arrivals, "retrieval": retrieval, "retrieval_daily": retrieval_daily,
            "retrieval_sla_seconds": 300, "workforce": workforce, "staffing": staffing, "reviews": reviews,
            "reviews_daily": reviews_daily, "parking": parking, "network_capacity": network_capacity}


@router.get("/reviews")
async def warehouse_reviews(
    start_date: date | None = None, end_date: date | None = None,
    business_id: UUID | None = None, facility_id: UUID | None = None,
    limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=100000),
    user: User = Depends(require_roles(*ADMIN_ROLES)), db: AsyncSession = Depends(get_analytical_db),
):
    params, scope = scoped_filter(user,business_id,facility_id,start_date,end_date)
    metadata = await require_publication(db)
    params.update(limit=limit + 1, offset=offset)
    rows = (await db.execute(text(f"""
        SELECT review_id,session_id,business_id,facility_id,reviewed_at,
            overall_rating,waiting_time_rating,staff_behavior_rating,vehicle_handling_rating,
            communication_rating,retrieval_seconds FROM dw.review_metrics WHERE {scope}
            AND reviewed_at>=:start AND reviewed_at<:end
        ORDER BY reviewed_at DESC,review_id DESC LIMIT :limit OFFSET :offset
    """), params)).mappings().all()
    return {**metadata, "source": "operational", "items": [dict(row) for row in rows[:limit]],
            "start_at": params["start"], "end_at": params["end"], "limit": limit, "offset": offset,
            "next_offset": offset+limit if len(rows)>limit else None}
