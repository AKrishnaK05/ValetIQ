"""Exercise intelligence advisory and the unmodified custody commit path on a disposable stack."""
from datetime import datetime
import json
from pathlib import Path
import tempfile
from time import monotonic

import httpx

from verify_analytical_stack import publish, matching_journey
from verify_operational_stack import VerificationStack, response, smoke_journey
from verify_streaming_stack import EXPECTED, await_result


def verify(stack):
    stack.compose("build","backend","admin_dashboard","relay","spark_stream",timeout=1800)
    stack.compose("up","-d","--no-build","--wait","--wait-timeout","150",
                  "admin_dashboard","relay","spark_stream",timeout=210)
    print("Disposable stack ready.",flush=True)
    with httpx.Client(base_url=stack.origin,timeout=15,trust_env=False) as client:
        journey = smoke_journey(stack,client)
        admin, guest, valet = (journey[key] for key in ("admin","guest","valet"))
        session, path = (journey[key] for key in ("session_id","session_path"))
        business = journey["business_id"]
        eta_path = "/api/v1/ml/predict/retrieval-time"
        shadow_path = "/api/v1/optimize/shadow"
        response(client,"POST",eta_path,401,json={"session_id":session})
        response(client,"POST",eta_path,403,headers=valet,json={"session_id":session})
        started = monotonic()
        eta = response(client,"POST",eta_path,200,headers=admin,json={"session_id":session}).json()
        eta_seconds = monotonic()-started
        assert eta["estimated_minutes"]==2.62 and eta["prediction_interval"] is None
        assert eta["model_source"]=="operational_travel_rule"
        response(client,"PATCH","/api/v1/valets/me/status",200,headers=valet,json={"availability_status":"OFF_DUTY"})
        response(client,"POST","/api/customer/ticket/retrieve",200,headers=guest)
        params = {"business_id":business}
        waiting = response(client,"GET",shadow_path,200,headers=admin,params=params).json()
        assert waiting["dispatch"] == [{"session_id":session,"valet_id":None}]
        response(client,"PATCH","/api/v1/valets/me/status",200,headers=valet,json={"availability_status":"AVAILABLE"})
        recommended = response(client,"GET",shadow_path,200,headers=admin,params=params).json()
        assert recommended["advisory_only"] and recommended["dispatch"][0]["valet_id"]
        response(client,"POST",f"{path}/retry-assignment",200,headers=admin)
        assert response(client,"GET",shadow_path,200,headers=admin,params=params).json()["dispatch"]==[]
        response(client,"POST",eta_path,200,headers=valet,json={"session_id":session})
        for stage in ("RETRIEVING","ON_THE_WAY","READY_FOR_PICKUP"):
            response(client,"POST",f"{path}/retrieval-progress",200,headers=valet,json={"stage":stage})
        code = response(client,"GET","/api/customer/ticket/handover-code",200,headers=guest).json()["otp"]
        response(client,"POST",f"{path}/verify-handover",200,headers=valet,json={"otp":code})
        ratings = {f"{name}_rating":5 for name in ("overall","waiting_time","staff_behavior","vehicle_handling","communication")}
        response(client,"POST","/api/customer/ticket/review",201,headers=guest,json=ratings)
        flags = [item for kind in EXPECTED for item in ("--expect",kind)]
        reconciled = await_result(lambda: matching_journey(stack,journey,flags),timeout=180)
        committed = publish(stack)
        assert committed["reconciliation"]["gold_events"]==len(EXPECTED)==reconciled["committed"]
        report = response(client,"GET","/api/v1/analytics/warehouse",200,headers=admin,params=params).json()
        assert report["retrieval"]["eligible"]==1
        demand = response(client,"POST","/api/v1/ml/predict/demand",200,headers=admin,json=params).json()
        assert demand["status"]=="unavailable" and demand["expected_60m"] is None
        assert datetime.fromisoformat(demand["feature_as_of"])
        models = response(client,"GET","/api/v1/ml/status",200,headers=admin).json()
        assert models["process_observations"]["eta"]["available"] >= 2
        assert models["process_observations"]["demand"]["unavailable"] >= 1
        print(json.dumps({"session":session,"business":business,"gold_events":len(EXPECTED),
                          "eta":eta,"eta_http_seconds":eta_seconds,"shadow":recommended,
                          "predicted_demand":demand,"observed_retrieval_seconds":report["retrieval"]["mean_seconds"]}),flush=True)
    stack.integration_tests()


def main():
    with tempfile.TemporaryDirectory(prefix="valetiq-phase6-") as temporary:
        stack = VerificationStack(Path(temporary))
        stack.profiles.append("streaming")
        stack.settings.update(STREAMING_ENABLED="true",WAREHOUSE_ENABLED="true",
                              KAFKA_EVENT_TOPIC=f"valetiq.test.{stack.project}")
        stack.write_env()
        print(f"Disposable project {stack.project}",flush=True)
        try:
            verify(stack)
        finally:
            stack.compose("down",check=False)


if __name__=="__main__":
    main()
