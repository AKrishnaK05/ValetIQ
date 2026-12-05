"""Verify the isolated simulation through the deployed HTTP and browser interfaces."""
import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
from time import monotonic, sleep
from urllib.parse import urlsplit
from uuid import uuid4

import httpx

from verify_browser import _wait_for, verify_browser
from verify_operational_stack import PHOTO, open_socket, response

VENUE = '[SIMULATED] Saffron Bistro'


def login(client, email, password):
    auth = response(client, 'POST', '/api/v1/auth/login', 200,
                    json=dict(email=email, password=password)).json()
    return auth, {'Authorization': 'Bearer ' + auth['access_token']}


def live_walkthrough(client, origin, admin, business, qr, evaluate, visible):
    socket_url = origin.replace('http://', 'ws://', 1) + f'/ws/admin/{business}'
    with open_socket(client, socket_url, admin, business=business) as socket:
        deadline = monotonic() + 35
        while not evaluate(visible('Stale')):
            if monotonic() > deadline:
                raise AssertionError('Command did not display its idle freshness state')
            sleep(.25)
        assert not evaluate(visible('Live socket offline'))
        assert socket.ping().wait(5), 'Connected WebSocket did not answer protocol ping'
        ticket = response(client, 'POST', '/api/customer/requests', 201, json=dict(
            business_identifier=qr['qr_token'], registration_number='SIMLIVE' + uuid4().hex[:8],
            vehicle_type='SEDAN', vehicle_model='Simulated walkthrough sedan',
            customer_name='Simulated Walkthrough Guest')).json()
        update = json.loads(socket.recv(timeout=10))
        assert update['type'] == 'session.updated'
        session = update['data']['session_id']
        _wait_for(lambda: evaluate(visible('Live ·')), 'fresh Command state after custody event')
        _wait_for(lambda: evaluate(visible(ticket['ticket_code'])), 'new ticket on Command')
    print('Idle Command showed Stale with no offline banner; socket ping and event delivery passed. New activity restored Live.')

    staff = [login(client, f'valet{i}@restauranta.com', 'Valet@123')[1] for i in range(1, 4)]
    path = f'/api/v1/sessions/{session}'
    guest = {'Authorization': 'Bearer ' + ticket['customer_token']}

    def accept(kind):
        for headers in staff:
            items = response(client, 'GET', '/api/v1/valets/me/assignments', 200, headers=headers).json()
            for item in items:
                if item['session_id'] == session and item['assignment_type'] == kind:
                    response(client, 'POST', '/api/v1/valets/assignments/' + item['assignment_id'] + '/respond',
                             200, headers=headers, json={'accept': True})
                    return headers
        raise AssertionError(f'No assigned Crew member for {kind}')

    crew = accept('COLLECTION')
    response(client, 'POST', path + '/collect', 200, headers=crew, json={'fuel_level_pct': 70})
    response(client, 'POST', path + '/photos', 200, headers=crew,
             files={'file': ('simulated.png', PHOTO, 'image/png')})
    response(client, 'POST', path + '/confirm-parked', 200, headers=crew, json={})
    response(client, 'POST', '/api/customer/ticket/retrieve', 200, headers=guest)
    crew = accept('RETRIEVAL')
    for stage in ('RETRIEVING', 'ON_THE_WAY', 'READY_FOR_PICKUP'):
        response(client, 'POST', path + '/retrieval-progress', 200, headers=crew, json={'stage': stage})
    code = response(client, 'GET', '/api/customer/ticket/handover-code', 200, headers=guest).json()['otp']
    response(client, 'POST', path + '/verify-handover', 200, headers=crew, json={'otp': code})
    ratings = {f'{name}_rating': 5 for name in
               ('overall', 'waiting_time', 'staff_behavior', 'vehicle_handling', 'communication')}
    response(client, 'POST', '/api/customer/ticket/review', 201, headers=guest, json=ratings)
    assert response(client, 'GET', '/api/customer/ticket', 200,
                    headers=guest).json()['session_status'] == 'COMPLETED'
    print(f'Live fictional custody completed with inspection, OTP and review: {session}', flush=True)


def verify(origin, chrome, walkthrough):
    with httpx.Client(base_url=origin, timeout=25, trust_env=False) as client:
        auth, admin = login(client, 'superadmin@valetiq.com', 'Admin@123')
        businesses = response(client, 'GET', '/api/v1/businesses', 200, headers=admin).json()
        business = next(b['business_id'] for b in businesses if b['business_name'] == VENUE)
        qr = response(client, 'GET', f'/api/v1/businesses/{business}/qr', 200, headers=admin).json()
        live = response(client, 'GET', '/api/v1/analytics/live-summary', 200, headers=admin,
                        params=dict(business_id=business)).json()
        demand = response(client, 'POST', '/api/v1/ml/predict/demand', 200, headers=admin,
                          json=dict(business_id=business)).json()
        assert demand['status'] == 'available' and demand['model_source'] == 'operational_rolling_hour', demand
        short, middle, long = (demand[f'expected_{n}m'] for n in (30, 60, 120))
        assert middle > 0 and short == middle / 2 and long == middle * 2
        assert live['vehicles_parked'] and live['parking_occupancy_pct'] and live['available_valets']
        now = datetime.now(timezone.utc).date()
        params = dict(business_id=business, start_date=str(now - timedelta(days=100)),
                      end_date=str(now + timedelta(days=1)))
        warehouse = response(client, 'GET', '/api/v1/analytics/warehouse', 200, headers=admin,
                             params=params).json()
        research = response(client, 'GET', '/api/v1/analytics/warehouse', 200, headers=admin,
                            params={**params, 'source': 'synthetic'}).json()
        assert warehouse['source'] == 'operational' and not research['arrivals_hourly']
        hour = Counter()
        for row in warehouse['arrivals_hourly']:
            local_bin = datetime.fromisoformat(row['period']).astimezone(timezone(timedelta(hours=5, minutes=30)))
            hour[local_bin.strftime('%H:%M')] += row['sessions']
        review_summary = warehouse['reviews']
        assert len(warehouse['parking']) == 2 and warehouse['retrieval']['eligible'] > 0
        assert all(review_summary[field] > 0 for field in (
            'review_count', 'overall', 'waiting_time', 'staff_behavior', 'vehicle_handling', 'communication'))
        for facility in warehouse['parking']:
            scoped = response(client, 'GET', '/api/v1/analytics/warehouse', 200, headers=admin,
                              params={**params, 'facility_id': facility['facility_id']}).json()
            assert len(scoped['parking']) == 1 and scoped['parking'][0]['assignments'] == facility['assignments']
            scoped_reviews = response(client, 'GET', '/api/v1/analytics/reviews', 200, headers=admin,
                                      params={**params, 'facility_id': facility['facility_id'], 'limit': 5}).json()
            assert scoped_reviews['items'] and all(
                row['facility_id'] == facility['facility_id'] for row in scoped_reviews['items'])
        distribution = Counter()
        offset = 0
        while offset is not None:
            page = response(client, 'GET', '/api/v1/analytics/reviews', 200, headers=admin,
                            params={**params, 'limit': 100, 'offset': offset}).json()
            distribution.update(row['overall_rating'] for row in page['items'])
            offset = page['next_offset']
        assert sum(distribution.values()) == review_summary['review_count']
        platform = response(client, 'GET', '/api/v1/platform/health', 200, headers=admin).json()
        print(json.dumps(dict(live=live, demand=demand, arrival_count=sum(hour.values()),
                              peak_ist=hour.most_common(3), parking=warehouse['parking'],
                              retrieval=warehouse['retrieval'], reviews=review_summary,
                              ratings=distribution, platform=platform), default=str), flush=True)

        def inspect(evaluate, visible):
            def click(button):
                script = ('Array.from(document.querySelectorAll("button")).find('
                          f'b=>(b.getAttribute("aria-label")||b.textContent.trim())==={json.dumps(button)})?.click()')
                evaluate(script)

            for label in ('Arrival Demand Forecast', 'Active Venue Sessions', 'Linked Pool Bays',
                          'Available Valets', 'Recent Session Activity'):
                _wait_for(lambda: evaluate(visible(label)), label)
            _wait_for(lambda: evaluate(visible('Model: operational_rolling_hour')), 'rolling-hour chart')
            click('Table')
            row_expression = """Array.from(document.querySelectorAll('table tbody tr'))
                .map(row => Array.from(row.cells).map(cell => cell.innerText.trim()))"""
            wanted = [[f'+{minutes} min', format(value, 'g')]
                      for minutes, value in zip((30, 60, 120), (short, middle, long))]
            _wait_for(lambda: evaluate(row_expression) == wanted, 'all three computed forecast values in Command')
            for label, expected in (
                ('Business Analytics', ('Retrieval Mean / P95', 'Parking Assignments', 'Workforce Throughput')),
                ('Customer Feedback', ('Total Reviews', 'Published Review Ratings', 'Communication')),
                ('Data Platform', ('Data Platform Observatory', 'Warehouse published', 'Spark Sink Batch')),
            ):
                click(label)
                for element in expected:
                    _wait_for(lambda: evaluate(visible(element)), element)
                if label == 'Customer Feedback':
                    first = evaluate("document.querySelector('tbody tr')?.innerText")
                    click('Next')
                    _wait_for(lambda: evaluate("document.querySelector('tbody tr')?.innerText") not in (None, first),
                              'second feedback page')
            click('Overview')
            if walkthrough:
                live_walkthrough(client, origin, admin, business, qr, evaluate, visible)

        with tempfile.TemporaryDirectory(prefix='valetiq-sim-browser-') as work:
            verify_browser(chrome, origin, dict(qr_path=urlsplit(qr['qr_url']).path, auth=auth),
                           VENUE, Path(work), inspect_command=inspect)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--origin', default='http://127.0.0.1:25173')
    parser.add_argument('--chrome', type=Path, default=Path(r'C:\Program Files\Google\Chrome\Application\chrome.exe'))
    parser.add_argument('--walkthrough', action='store_true')
    args = parser.parse_args()
    verify(args.origin, args.chrome, args.walkthrough)
