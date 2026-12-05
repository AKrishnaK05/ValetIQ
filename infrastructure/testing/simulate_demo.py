"""Run simulated work through the real custody services on the isolated demo DB."""
import argparse
import ast
import asyncio
import base64
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import heapq
import itertools
import json
from math import log
import os
import random

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.customer import CustomerReviewRequest, submit_customer_review
from app.core import customer_access
from app.core.exceptions import ConflictError
from app.database.session import engine
from app.models import operations
from app.models.enums import ValetAvailability, VehicleSize
from app.models.tenancy import Business
from app.models.users import User, ValetStaff
from app.services import allocation, dispatch, event_bus, lifecycle, notification_service, otp_service

UTC = timezone.utc
VENUE = '[SIMULATED] Saffron Bistro'
DATABASE = 'valetiq_academic_simulation'
LOCK = 785206122
LOCAL = timezone(timedelta(hours=5, minutes=30))


class SimulationClock(datetime):
    instant = None

    @classmethod
    def now(cls, tz=None):
        if tz is None:
            return cls.instant.astimezone(UTC).replace(tzinfo=None)
        return cls.instant.astimezone(tz)


async def suppress_uncommitted_realtime(*_args, **_kwargs):
    # The regular services commit savepoints in the loader's open transaction.
    # Redis cannot see this transaction and must not advertise staged visits.
    return None


@lru_cache
def profile(name):
    code = ast.parse(base64.b64decode(os.environ['SIMULATION_CALIBRATION']))
    assignment = next(node for node in code.body
                      if isinstance(node, ast.AnnAssign) and node.target.id == name)
    return ast.literal_eval(assignment.value)['RESTAURANT']


@dataclass
class Visit:
    number: int
    size: VehicleSize
    dwell: int
    cancelled: bool
    review: bool
    keep_parked: bool = False
    session_id: str = ''
    customer_id: str = ''
    valet_id: str = ''
    otp: str = ''
    parked_at: datetime | None = None
    requested_at: datetime | None = None
    wait_seconds: int = 0


class Workload:
    def __init__(self, db, business, staff, rng, key):
        self.db = db
        self.business = business
        self.staff = staff
        self.rng = rng
        self.key = key
        self.queue = []
        self.order = itertools.count()
        self.active = 0
        self.arrivals = 0

    def schedule(self, when, phase, visit):
        heapq.heappush(self.queue, (when, next(self.order), phase, visit))

    def add(self, when, number, recent=False, keep_parked=False, group=False):
        rng = self.rng
        size_mix = (0, 12, 88) if group else (24, 53, 23)
        size = rng.choices(list(VehicleSize), weights=size_mix)[0]
        median, sigma = profile('STAY_DURATION_PARAMS')
        minutes = rng.randint(5, 7) if recent else max(28, min(210, rng.lognormvariate(log(median), sigma)))
        visit = Visit(number, size, round(minutes * 60), not recent and rng.random() < .045,
                      rng.random() < .48, keep_parked)
        self.schedule(when, 'arrive', visit)

    async def coverage(self, when):
        hour = when.astimezone(LOCAL).hour
        for index, valet in enumerate(self.staff):
            if valet.active_assignment_count == 0:
                on_duty = index < 2 or 11 <= hour <= 14 or 18 <= hour <= 23
                valet.availability_status = ValetAvailability.AVAILABLE if on_duty else ValetAvailability.ON_BREAK
        await self.db.flush()

    async def advance(self, when, phase, v):
        db = self.db
        rng = self.rng
        business_id = self.business.business_id
        valet = next((staff for staff in self.staff if staff.valet_id == v.valet_id), None)
        if phase == 'arrive':
            await self.coverage(when)
            session, assigned, _ = await lifecycle.create_valet_request(
                db, business_id=business_id, customer_phone=f'SIM-{self.key}-{v.number}',
                customer_name=f'Simulated Guest {v.number:05}', registration_number=f'SIM{self.key[-6:]}{v.number:05}',
                vehicle_model=f'Simulated {v.size.value.title()}', vehicle_type='SUV' if v.size == VehicleSize.LARGE else 'SEDAN',
                vehicle_size=v.size, fuel_type='PETROL',
            )
            v.session_id, v.customer_id = session.session_id, session.customer_id
            v.valet_id = assigned['valet_id'] if assigned else ''
            await db.execute(text('INSERT INTO academic_simulation.visits VALUES (:id,:batch)'),
                             dict(id=v.session_id, batch=self.key))
            await db.commit()
            self.arrivals += 1
            if self.arrivals % 500 == 0:
                print(f'{self.arrivals} planned visits staged in the open batch', flush=True)
            self.schedule(when + timedelta(seconds=rng.randint(65, 165)), 'cancel' if v.cancelled else 'collect', v)
        elif phase == 'cancel':
            await lifecycle.cancel_valet_session(db, session_id=v.session_id, actor_id='academic-simulation',
                                                reason='Simulated customer changed plans')
        elif phase == 'collect':
            if valet is None:
                valet = await db.scalar(dispatch.eligible_valet_query(business_id))
                if valet is None:
                    self.schedule(when + timedelta(minutes=1), phase, v)
                    return
                v.valet_id = valet.valet_id
            try:
                _, location = await lifecycle.collect_and_inspect_vehicle(
                    db, session_id=v.session_id, valet=valet, fuel_level_pct=rng.randint(20, 98),
                    odometer_km=None, existing_damage_flag=False, damage_notes=None, photo_urls=[])
            except ConflictError as error:
                if error.detail['code'] != 'NO_COMPATIBLE_SPACE_AVAILABLE':
                    raise
                await db.rollback()
                await db.refresh(self.business)
                for member in self.staff:
                    await db.refresh(member)
                self.schedule(when + timedelta(minutes=2), phase, v)
                return
            self.active += 1
            drive = 240 if 'Central' in location.get('facility_name', '') else 140
            self.schedule(when + timedelta(seconds=drive + rng.randint(20, 80)), 'park', v)
        elif phase == 'park':
            await lifecycle.confirm_parked(db, session_id=v.session_id, valet=valet)
            v.parked_at = when
            if not v.keep_parked:
                self.schedule(when + timedelta(seconds=v.dwell), 'retrieve', v)
        elif phase == 'retrieve':
            if not await db.scalar(dispatch.eligible_valet_query(business_id)):
                self.schedule(when + timedelta(minutes=1), phase, v)
                return
            _, assigned = await lifecycle.request_retrieval(db, session_id=v.session_id, actor_id=v.customer_id)
            if not assigned:
                raise RuntimeError('Retrieval dispatch did not assign eligible staff')
            v.valet_id = assigned['valet_id']
            v.requested_at = when
            v.wait_seconds = assigned['eta_sec'] + self.active * 5 + rng.randint(15, 110)
            self.schedule(when + timedelta(seconds=rng.randint(20, 85)), 'start', v)
        elif phase == 'start':
            await lifecycle.advance_retrieval_progress(db, session_id=v.session_id, valet=valet,
                                                       stage='RETRIEVING', actor_id=valet.user_id)
            self.schedule(v.requested_at + timedelta(seconds=v.wait_seconds), 'ready', v)
        elif phase == 'ready':
            _, v.otp = await lifecycle.advance_retrieval_progress(
                db, session_id=v.session_id, valet=valet, stage='READY_FOR_PICKUP', actor_id=valet.user_id)
            self.schedule(when + timedelta(seconds=rng.randint(25, 90)), 'handover', v)
        elif phase == 'handover':
            await lifecycle.complete_handover(db, session_id=v.session_id, actor_type='STAFF',
                                              actor_id=valet.user_id, valet_id=valet.valet_id, otp_input=v.otp)
            self.active -= 1
            if v.review:
                self.schedule(when + timedelta(seconds=rng.randint(40, 120)), 'review', v)
        elif phase == 'review':
            waiting = max(1, min(5, round(5.6 - v.wait_seconds / 240 + rng.gauss(0, .65))))
            ratings = [max(1, min(5, round(rng.gauss(4.4, .75)))) for _ in range(3)]
            await submit_customer_review(
                CustomerReviewRequest(overall_rating=round((2 * waiting + sum(ratings)) / 5),
                                      waiting_time_rating=waiting, staff_behavior_rating=ratings[0],
                                      vehicle_handling_rating=ratings[1], communication_rating=ratings[2],
                                      written_feedback='Academic simulation: fictional review.'),
                await db.get(operations.ValetSession, v.session_id), db)

    async def run(self, cutoff):
        while self.queue:
            when, _, phase, visit = heapq.heappop(self.queue)
            if when > cutoff:
                if phase in ('retrieve', 'review') and self.key != 'history':
                    continue
                raise RuntimeError(f'Simulation phase {phase} exceeds cutoff; no batch was committed')
            SimulationClock.instant = when
            await self.advance(when, phase, visit)


async def generate(args):
    now = datetime.now(UTC).replace(microsecond=0)
    key = 'history' if args.mode == 'history' else f'R{int(now.timestamp()) // 1800}'
    rng = random.Random(f'{args.seed}:{key}')
    async with engine.begin() as connection:
        if await connection.scalar(text('SELECT current_database()')) != DATABASE:
            raise RuntimeError('Refusing to write outside the explicitly isolated simulation database')
        await connection.execute(text('SELECT pg_advisory_xact_lock(:key)'), dict(key=LOCK))
        await connection.execute(text('CREATE SCHEMA IF NOT EXISTS academic_simulation'))
        await connection.execute(text('''CREATE TABLE IF NOT EXISTS academic_simulation.batches (
            batch text PRIMARY KEY, seed integer NOT NULL, days integer NOT NULL,
            daily_arrivals integer NOT NULL, anchored_at timestamptz NOT NULL)'''))
        await connection.execute(text('''CREATE TABLE IF NOT EXISTS academic_simulation.visits (
            session_id varchar(36) PRIMARY KEY REFERENCES valet_sessions,
            batch text NOT NULL REFERENCES academic_simulation.batches)'''))
        previous = (await connection.execute(text('SELECT * FROM academic_simulation.batches WHERE batch=:key'),
                                             dict(key=key))).mappings().first()
        if previous:
            if args.mode == 'history' and (args.seed, args.days, args.daily_arrivals) != (
                    previous['seed'], previous['days'], previous['daily_arrivals']):
                raise RuntimeError('Historical data already exists with different parameters; reuse the prepared batch')
            print(f'Reusing committed simulation batch {key}')
            return
        if args.mode == 'recent' and not await connection.scalar(text(
                "SELECT EXISTS(SELECT 1 FROM academic_simulation.batches WHERE batch='history')")):
            raise RuntimeError('Prepare historical data first')
        latest = await connection.scalar(text('SELECT max(created_at) FROM outbox_events'))
        if args.mode == 'history' and latest is not None:
            raise RuntimeError('Refusing to backdate history over pre-existing custody activity')
        if args.mode == 'recent' and latest and latest > now - timedelta(minutes=20):
            print('Reusing recent activity to avoid overlapping parking intervals and duplicate refreshes')
            return
        await connection.execute(text('INSERT INTO academic_simulation.batches VALUES (:key,:seed,:days,:daily,:now)'),
                                 dict(key=key, seed=args.seed, days=args.days, daily=args.daily_arrivals, now=now))
        SimulationClock.instant = now
        for module in (allocation, customer_access, dispatch, event_bus, lifecycle, notification_service,
                       operations, otp_service):
            module.datetime = SimulationClock
        event_bus.broadcast_realtime = suppress_uncommitted_realtime
        lifecycle.broadcast_realtime = suppress_uncommitted_realtime
        async with AsyncSession(bind=connection, expire_on_commit=False, join_transaction_mode='create_savepoint') as db:
            business = await db.scalar(select(Business).where(Business.business_code == 'REST-A'))
            if business is None:
                raise RuntimeError('Seed the isolated project before loading the simulation')
            business.business_name = VENUE
            staff = (await db.scalars(select(ValetStaff).join(User).where(
                ValetStaff.business_id == business.business_id).order_by(User.email))).all()
            await db.commit()
            run = Workload(db, business, staff, rng, key)
            if args.mode == 'history':
                end = now.astimezone(LOCAL).replace(hour=0, minute=0, second=0) - timedelta(days=1)
                for offset in range(args.days):
                    day = end - timedelta(days=args.days - offset)
                    daily = args.daily_arrivals * profile('DOW_MULTIPLIERS')[day.weekday()]
                    daily *= 1.4 if rng.random() < .09 else 1
                    count = max(5, round(rng.gauss(daily, max(3, daily ** .5))))
                    hours = rng.choices(range(24), weights=profile('HOURLY_ARRIVAL_PROFILES'), k=count)
                    for hour in hours:
                        run.add(day + timedelta(hours=hour, seconds=rng.randrange(3600)), next(run.order))
                    if offset % 12 == 4:
                        for member in range(8):
                            run.add(day + timedelta(hours=19, minutes=2 * member), next(run.order), group=True)
            else:
                start = now - timedelta(minutes=39)
                if latest:
                    start = max(start, latest + timedelta(seconds=1))
                parked = await db.scalar(text("SELECT count(*) FROM valet_sessions WHERE session_status='PARKED'"))
                for index in range(6):
                    run.add(start + timedelta(seconds=index * 32), index, recent=True,
                            keep_parked=index < max(0, 2 - parked))
            await run.run(now)
            for valet in staff:
                if valet.active_assignment_count == 0:
                    valet.availability_status = ValetAvailability.AVAILABLE
            await db.commit()
        counts = (await connection.execute(text("""
            SELECT count(*) AS sessions, min(request_timestamp) AS first_arrival,
                   max(request_timestamp) AS last_arrival,
                   count(*) FILTER (WHERE session_status='COMPLETED') AS completed,
                   count(*) FILTER (WHERE session_status='CANCELLED') AS cancelled,
                   count(*) FILTER (WHERE session_status='PARKED') AS parked,
                   count(r.review_id) AS reviews
            FROM valet_sessions s JOIN academic_simulation.visits v USING(session_id)
            LEFT JOIN reviews r USING(session_id) WHERE v.batch=:key
        """), dict(key=key))).mappings().one()
        print(json.dumps(dict(counts), default=str))
        if args.pilot:
            await connection.rollback()
            print('Pilot rolled back; no simulated visits or events were committed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('history', 'recent'))
    parser.add_argument('--days', type=int, default=90)
    parser.add_argument('--daily-arrivals', type=int, default=12)
    parser.add_argument('--seed', type=int, default=1207)
    parser.add_argument('--pilot', action='store_true')
    asyncio.run(generate(parser.parse_args()))
