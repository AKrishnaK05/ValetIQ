INSERT INTO dw.dim_business
SELECT business_id::uuid, business_name, business_type::text FROM public.businesses
ON CONFLICT (business_id) DO UPDATE SET
    (business_name, business_type) = (excluded.business_name, excluded.business_type)
WHERE (dim_business.business_name, dim_business.business_type)
    IS DISTINCT FROM (excluded.business_name, excluded.business_type);

INSERT INTO dw.dim_facility
SELECT facility_id::uuid, facility_name, total_capacity FROM public.parking_facilities
ON CONFLICT (facility_id) DO UPDATE SET
    (facility_name, nominal_capacity) = (excluded.facility_name, excluded.nominal_capacity)
WHERE (dim_facility.facility_name, dim_facility.nominal_capacity)
    IS DISTINCT FROM (excluded.facility_name, excluded.nominal_capacity);

INSERT INTO dw.dim_space
SELECT space_id::uuid, facility_id::uuid, zone, vehicle_size_compatibility::text FROM public.parking_spaces
ON CONFLICT (space_id) DO UPDATE SET (facility_id, zone, vehicle_size) =
    (excluded.facility_id, excluded.zone, excluded.vehicle_size)
WHERE (dim_space.facility_id, dim_space.zone, dim_space.vehicle_size)
    IS DISTINCT FROM (excluded.facility_id, excluded.zone, excluded.vehicle_size);

INSERT INTO dw.dim_staff
SELECT valet_id::uuid, business_id::uuid, availability_status::text FROM public.valet_staff
ON CONFLICT (valet_id) DO UPDATE SET availability = excluded.availability
WHERE dim_staff.availability IS DISTINCT FROM excluded.availability;

DELETE FROM dw.business_facility as d
WHERE NOT EXISTS (
    SELECT 1 FROM public.business_facility_links as l
    WHERE l.is_active AND l.business_id=d.business_id::text AND l.facility_id=d.facility_id::text
);
INSERT INTO dw.business_facility
SELECT business_id::uuid, facility_id::uuid FROM public.business_facility_links WHERE is_active
ON CONFLICT DO NOTHING;

INSERT INTO dw.fact_session
SELECT 'operational', s.session_id::uuid, s.business_id::uuid,
       p.facility_id::uuid, v.vehicle_size::text, s.session_status::text,
       s.request_timestamp, s.collection_timestamp, s.parking_timestamp,
       s.retrieval_request_timestamp, s.vehicle_ready_timestamp, s.handover_timestamp
FROM public.valet_sessions s
JOIN public.vehicles v USING(vehicle_id)
LEFT JOIN LATERAL (
    SELECT facility_id FROM public.parking_assignments p
    WHERE p.session_id=s.session_id ORDER BY assigned_at DESC, assignment_id DESC LIMIT 1
) p ON true
WHERE NOT s.is_synthetic
ON CONFLICT (source, session_id) DO UPDATE SET
    (facility_id, vehicle_size, status, requested_at, received_at,
     parked_at, retrieval_requested_at, ready_at, handed_over_at) =
    (excluded.facility_id, excluded.vehicle_size, excluded.status, excluded.requested_at, excluded.received_at,
     excluded.parked_at, excluded.retrieval_requested_at, excluded.ready_at, excluded.handed_over_at)
WHERE (fact_session.facility_id, fact_session.vehicle_size, fact_session.status, fact_session.requested_at,
       fact_session.received_at, fact_session.parked_at, fact_session.retrieval_requested_at,
       fact_session.ready_at, fact_session.handed_over_at) IS DISTINCT FROM
      (excluded.facility_id, excluded.vehicle_size, excluded.status, excluded.requested_at,
       excluded.received_at, excluded.parked_at, excluded.retrieval_requested_at,
       excluded.ready_at, excluded.handed_over_at);

INSERT INTO dw.fact_parking
    (assignment_id,session_id,business_id,space_id,facility_id,assigned_at,parked_at,released_at)
SELECT p.assignment_id::uuid,s.session_id::uuid,s.business_id::uuid,p.space_id::uuid,
       p.facility_id::uuid,p.assigned_at,coalesce(p.parking_confirmed_at,
          CASE WHEN p.allocation_method='MANUAL_OVERRIDE' AND s.parking_timestamp<=p.assigned_at
               THEN p.assigned_at END),p.released_at
FROM public.parking_assignments p JOIN public.valet_sessions s USING(session_id)
WHERE NOT s.is_synthetic
ON CONFLICT (assignment_id) DO UPDATE SET
    (space_id,facility_id,parked_at,released_at) = (excluded.space_id,excluded.facility_id,excluded.parked_at,excluded.released_at)
WHERE (fact_parking.space_id,fact_parking.facility_id,fact_parking.parked_at,fact_parking.released_at) IS DISTINCT FROM
      (excluded.space_id,excluded.facility_id,excluded.parked_at,excluded.released_at);

INSERT INTO dw.fact_workforce
    (assignment_id,session_id,business_id,valet_id,task_type,status,assigned_at,started_at,completed_at)
SELECT a.assignment_id::uuid,s.session_id::uuid,s.business_id::uuid,a.valet_id::uuid,
       a.assignment_type::text,a.status::text,a.assigned_at,a.started_at,a.completed_at
FROM public.valet_assignments a JOIN public.valet_sessions s USING(session_id)
WHERE NOT s.is_synthetic
ON CONFLICT (assignment_id) DO UPDATE SET (status,started_at,completed_at) =
    (excluded.status,excluded.started_at,excluded.completed_at)
WHERE (fact_workforce.status,fact_workforce.started_at,fact_workforce.completed_at) IS DISTINCT FROM
      (excluded.status,excluded.started_at,excluded.completed_at);

INSERT INTO dw.fact_review
    (review_id,session_id,business_id,reviewed_at,overall_rating,waiting_time_rating,
     staff_behavior_rating,vehicle_handling_rating,communication_rating)
SELECT r.review_id::uuid,r.session_id::uuid,r.business_id::uuid,r.review_timestamp,
       r.overall_rating,r.waiting_time_rating,r.staff_behavior_rating,r.vehicle_handling_rating,r.communication_rating
FROM public.reviews r JOIN public.valet_sessions s USING(session_id)
WHERE NOT s.is_synthetic
ON CONFLICT (review_id) DO NOTHING;

INSERT INTO dw.fact_capacity
SELECT date_trunc('hour', transaction_timestamp(),'UTC'), f.facility_id, f.nominal_capacity,
       count(*) FILTER (WHERE p.occupancy_status::text='OCCUPIED'),
       count(*) FILTER (WHERE p.occupancy_status::text='RESERVED'),
       count(*) FILTER (WHERE p.occupancy_status::text='AVAILABLE'),
       count(*) FILTER (WHERE p.occupancy_status::text='BLOCKED')
FROM dw.dim_facility f JOIN public.parking_facilities live ON live.facility_id=f.facility_id::text
LEFT JOIN public.parking_spaces p ON p.facility_id=live.facility_id
GROUP BY f.facility_id
ON CONFLICT (observed_at,facility_id) DO UPDATE SET
    (nominal,occupied,reserved,available,blocked) =
    (excluded.nominal,excluded.occupied,excluded.reserved,excluded.available,excluded.blocked);
