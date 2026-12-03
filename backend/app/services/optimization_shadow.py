"""Construct bounded, read-only recommendations from tenant-authorized operational state."""
from datetime import datetime, timezone

from sqlalchemy import exists, select

from app.core.config import get_settings
from app.core.resources import ACTIVE_ASSIGNMENT
from app.models.enums import FacilityStatus, ParkingAssignmentStatus, SessionStatus, SpaceOccupancy, ValetAssignmentType
from app.models.operations import ParkingAssignment, ValetAssignment, ValetSession
from app.models.tenancy import BusinessFacilityLink, ParkingFacility, ParkingSpace
from app.models.users import Vehicle
from app.services.allocation import COMPATIBLE_SIZES
from app.services.dispatch import eligible_valet_query

ACTIVE_PARKING = (ParkingAssignmentStatus.RESERVED, ParkingAssignmentStatus.OCCUPIED)


async def shadow_recommendations(db,business_id):
    observed = datetime.now(timezone.utc)
    live_space_assignment = exists(select(ParkingAssignment.assignment_id).where(
        ParkingAssignment.space_id==ParkingSpace.space_id,ParkingAssignment.status.in_(ACTIVE_PARKING)))
    live_session_assignment = exists(select(ParkingAssignment.assignment_id).where(
        ParkingAssignment.session_id==ValetSession.session_id,ParkingAssignment.status.in_(ACTIVE_PARKING)))
    arrivals = (await db.execute(select(ValetSession.session_id,Vehicle.vehicle_size)
        .join(Vehicle,Vehicle.vehicle_id==ValetSession.vehicle_id)
        .where(ValetSession.business_id==business_id,ValetSession.session_status==SessionStatus.RECEIVED,
               ~ValetSession.is_synthetic,~live_session_assignment)
        .order_by(ValetSession.request_timestamp,ValetSession.session_id).limit(24))).all()
    occupied = exists(select(ParkingAssignment.assignment_id).where(
        ParkingAssignment.space_id==ParkingSpace.space_id,ParkingAssignment.status.in_(ACTIVE_PARKING)))
    from sqlalchemy import func
    inventory = (await db.execute(select(ParkingFacility.facility_id,ParkingFacility.total_capacity,
        BusinessFacilityLink.distance_meters,ParkingFacility.base_hourly_cost,
        func.count().filter(ParkingSpace.occupancy_status.in_([SpaceOccupancy.RESERVED,SpaceOccupancy.OCCUPIED])|occupied)
    ).select_from(BusinessFacilityLink).join(ParkingFacility)
     .join(ParkingSpace,ParkingSpace.facility_id==ParkingFacility.facility_id)
     .where(BusinessFacilityLink.is_active.is_(True),BusinessFacilityLink.business_id==business_id,
            ParkingFacility.facility_status==FacilityStatus.ACTIVE)
     .group_by(ParkingFacility.facility_id,ParkingFacility.total_capacity,BusinessFacilityLink.distance_meters,
               ParkingFacility.base_hourly_cost)
     .order_by(BusinessFacilityLink.distance_meters,ParkingFacility.facility_id).limit(12))).all()
    by_facility = {row[0]:list(row[1:]) for row in inventory}
    slots = (await db.execute(select(ParkingSpace.space_id,ParkingSpace.facility_id,ParkingSpace.vehicle_size_compatibility)
        .where(ParkingSpace.facility_id.in_(by_facility),ParkingSpace.is_active.is_(True),
               ParkingSpace.occupancy_status==SpaceOccupancy.AVAILABLE,~live_space_assignment)
        .order_by(ParkingSpace.facility_id,ParkingSpace.zone,ParkingSpace.row_label,ParkingSpace.slot_number)
        .limit(1000))).all() if arrivals and by_facility else []
    parking = []
    for session,size in arrivals:
        eligible = [row for row in slots if row[2] in COMPATIBLE_SIZES[size]
                    and by_facility[row[1]][3]<by_facility[row[1]][0]]
        if eligible:
            def score(row):
                capacity,distance,price,occupied_count = by_facility[row[1]]
                return distance+2.5*price+500*max(0,occupied_count/capacity-0.85)+35*(row[2]!=size)
            chosen = min(eligible,key=score)
            by_facility[chosen[1]][3] += 1
            slots.remove(chosen)
        else:
            chosen = (None,None,None)
        parking.append({"session_id":session,"space_id":chosen[0],"facility_id":chosen[1]})
    already_dispatched = exists(select(ValetAssignment.assignment_id).where(
        ValetAssignment.session_id==ValetSession.session_id,
        ValetAssignment.assignment_type==ValetAssignmentType.RETRIEVAL,
        ValetAssignment.status.in_(ACTIVE_ASSIGNMENT)))
    pending = (await db.execute(select(ValetSession.session_id,ParkingAssignment.facility_id)
        .join(ParkingAssignment,ParkingAssignment.session_id==ValetSession.session_id)
        .join(BusinessFacilityLink,(BusinessFacilityLink.facility_id==ParkingAssignment.facility_id)
              &(BusinessFacilityLink.business_id==ValetSession.business_id))
        .where(ValetSession.business_id==business_id,~ValetSession.is_synthetic,
               ValetSession.session_status==SessionStatus.RETRIEVAL_REQUESTED,
               ParkingAssignment.status==ParkingAssignmentStatus.OCCUPIED,BusinessFacilityLink.is_active.is_(True),
               ~already_dispatched)
        .order_by(ValetSession.retrieval_request_timestamp,ValetSession.session_id).limit(24))).all()
    valets = (await db.scalars(eligible_valet_query(business_id).limit(24))).all() if pending else []
    loads = {v.valet_id:v.active_assignment_count for v in valets}
    dispatch = []
    for session,facility in pending:
        available = [v for v in valets if loads[v.valet_id]<get_settings().VALET_MAX_ACTIVE_ASSIGNMENTS]
        chosen = min(available,key=lambda v:(loads[v.valet_id],v.current_facility_id!=facility,v.valet_id),
                     default=None)
        if chosen is not None:
            loads[chosen.valet_id] += 1
        dispatch.append({"session_id":session,"valet_id":chosen.valet_id if chosen else None})
    return {"source":"operational_snapshot","business_id":business_id,"observed_at":observed,
            "advisory_only":True,"parking":parking,"dispatch":dispatch}
