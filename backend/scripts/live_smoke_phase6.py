"""Phase 6 live end-to-end smoke test against the running FastAPI backend.

Runs through Supabase Auth, RF-DEMO-0001 donor matching and split allocation,
NGO reject/reallocate/accept, collector PIN handover, all five custody stages,
shelter and community fridge reports, a fresh donor donation with spoilage,
Admin exception and disposal, evidence review, notifications, and audit logs.

Prerequisites:
- Backend running at http://localhost:8000 with DEMO_MODE=false.
- Supabase Auth users seeded via `python -m app.scripts.seed_supabase_auth`.
- Fresh local seed: `python -m app.scripts.seed_synthetic --reset`.
"""

from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = ROOT / ".env"
API = "http://localhost:8000/api/v1"
SEED_PASSWORD = "MealOnWheel@2026"


def load_env() -> dict[str, str]:
    env: dict[str, str] = {}
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            key, value = line.split("=", 1)
            env[key.strip()] = value.strip()
    return env


ENV = load_env()
SUPABASE_URL = ENV["SUPABASE_URL"].rstrip("/")
SUPABASE_ANON_KEY = ENV["VITE_SUPABASE_ANON_KEY"]


def request(
    method: str,
    url: str,
    body: Any | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, Any]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    hdrs = dict(headers or {})
    if data is not None:
        hdrs["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=40) as resp:
            raw = resp.read()
            return resp.status, json.loads(raw or b"null")
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            return exc.code, json.loads(raw or b"null")
        except Exception:
            return exc.code, raw.decode("utf-8", "replace")


def login(email: str) -> dict[str, str]:
    status, payload = request(
        "POST",
        f"{SUPABASE_URL}/auth/v1/token?grant_type=password",
        {"email": email, "password": SEED_PASSWORD},
        {"apikey": SUPABASE_ANON_KEY},
    )
    assert status == 200, f"Supabase login failed for {email}: {status} {payload}"
    return {"Authorization": f"Bearer {payload['access_token']}"}


def api(
    method: str,
    path: str,
    body: Any | None = None,
    auth: dict[str, str] | None = None,
    *,
    idempotent: bool = True,
) -> tuple[int, Any]:
    headers = dict(auth or {})
    if method in {"POST", "PUT", "PATCH"} and idempotent:
        headers["Idempotency-Key"] = str(uuid.uuid4())
    return request(method, API + path, body, headers)


def must(status: int, payload: Any, expected: tuple[int, ...], label: str) -> Any:
    assert status in expected, f"{label} failed: {status} {payload}"
    print(f"PASS {label}: {status}")
    return payload


def refresh_capacity(
    auth: dict[str, str],
    *,
    capacity: int,
    categories: list[str],
    cold: bool,
    hot: bool,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    status, payload = api(
        "PUT",
        "/ngos/me/capacity",
        {
            "unit_code": "SERVINGS",
            "current_demand": min(80, capacity),
            "available_intake_capacity": capacity,
            "minimum_quantity": 10,
            "partial_acceptance_allowed": True,
            "food_categories_accepted": categories,
            "collection_availability": {"note": "Fresh smoke window"},
            "collection_capability": "NGO_OWN",
            "storage_capability": {
                "cold_storage": cold,
                "hot_holding": hot,
                "frozen_storage": False,
                "reheating_available": hot,
                "insulated_containers": True,
            },
            "window_start": (now - timedelta(minutes=5)).isoformat(),
            "window_end": (now + timedelta(hours=6)).isoformat(),
        },
        auth,
    )
    return must(status, payload, (200,), "refresh capacity")


def find_group(donation: dict[str, Any], group_id: str) -> dict[str, Any]:
    return next(g for g in donation["allocation_groups"] if g["id"] == group_id)


def candidate_for(
    match_payload: dict[str, Any], ngo_id: str, item_id: str
) -> dict[str, Any]:
    del item_id
    candidates = [
        c for c in match_payload["candidates"] if c["ngo_id"] == ngo_id and c["eligible"]
    ]
    assert candidates, f"No eligible candidate for NGO {ngo_id}"
    return candidates[0]


def verify_custody_stages(group: dict[str, Any], label: str) -> None:
    stages = {
        cp["stage"]
        for item in group["items"]
        for cp in item.get("custody_checkpoints", [])
    }
    expected = {"DONOR_PREP", "PICKUP", "TRANSPORT", "HANDOVER", "DISTRIBUTION"}
    assert expected.issubset(stages), f"{label} custody stages missing: {expected - stages}"
    print(f"PASS {label} 5 custody stages present: {sorted(stages)}")


def run() -> None:
    now = datetime.now(UTC)
    donor = login("donor@mealonwheel.demo")
    sahyog = login("sahyog@mealonwheel.demo")
    udaan = login("udaan@mealonwheel.demo")
    fridge = login("fridge@mealonwheel.demo")
    admin = login("admin@mealonwheel.demo")
    print("PASS Supabase Auth logins for donor, Sahyog, Udaan, Fridge, Admin")

    sahyog_id = must(*api("GET", "/ngos/me", auth=sahyog), (200,), "Sahyog /ngos/me")["id"]
    udaan_id = must(*api("GET", "/ngos/me", auth=udaan), (200,), "Udaan /ngos/me")["id"]
    fridge_id = must(*api("GET", "/ngos/me", auth=fridge), (200,), "Fridge /ngos/me")["id"]
    refresh_capacity(
        sahyog,
        capacity=600,
        categories=["PREPARED_MEAL", "PRE_PACKED", "CHILLED_DESSERT"],
        cold=True,
        hot=True,
    )
    refresh_capacity(
        udaan,
        capacity=600,
        categories=["PREPARED_MEAL", "PRE_PACKED", "CHILLED_DESSERT"],
        cold=True,
        hot=True,
    )
    refresh_capacity(
        fridge,
        capacity=300,
        categories=["CHILLED_DESSERT", "PRE_PACKED"],
        cold=True,
        hot=False,
    )

    # Load RF-DEMO-0001 and run matching for its hot items.
    status, donations = api("GET", "/donations", auth=donor)
    donations_list = must(status, donations, (200,), "donor donation list")
    demo_donation = next(d for d in donations_list if d["reference_code"] == "RF-DEMO-0001")
    status, detail = api("GET", f"/donations/{demo_donation['id']}", auth=donor)
    detail = must(status, detail, (200,), "RF-DEMO-0001 detail")
    items_by_name = {item["name"]: item for item in detail["items"]}
    rice = items_by_name["Vegetable Rice"]
    dal = items_by_name["Dal Tadka"]
    dessert = items_by_name["Chilled Dessert Trays"]

    match_results: dict[str, dict[str, Any]] = {}
    for item in (rice, dal, dessert):
        st, match = api(
            "POST",
            f"/donations/{demo_donation['id']}/matching-candidates",
            {"donation_item_id": item["id"], "max_results": 20, "include_ineligible": True},
            donor,
        )
        match_results[item["name"]] = must(st, match, (200,), f"match {item['name']}")
    eta_sources = sorted(
        {
            c.get("eta_source")
            for m in match_results.values()
            for c in m["candidates"]
            if c.get("eta_source")
        }
    )
    print(f"INFO matching eta sources: {eta_sources}")

    # 1) Offer to Sahyog, then reject it.
    sahyog_rice = candidate_for(match_results["Vegetable Rice"], sahyog_id, rice["id"])
    sahyog_dal = candidate_for(match_results["Dal Tadka"], sahyog_id, dal["id"])
    status, created = api(
        "POST",
        f"/donations/{demo_donation['id']}/allocations",
        {
            "splits": [
                {
                    "donation_item_id": rice["id"],
                    "ngo_id": sahyog_id,
                    "capacity_window_id": sahyog_rice["capacity_window_id"],
                    "unit_code": "SERVINGS",
                    "allocated_quantity": 80,
                },
                {
                    "donation_item_id": dal["id"],
                    "ngo_id": sahyog_id,
                    "capacity_window_id": sahyog_dal["capacity_window_id"],
                    "unit_code": "SERVINGS",
                    "allocated_quantity": 60,
                },
            ],
            "donor_confirmed": True,
        },
        donor,
    )
    must(status, created, (201,), "split RF-DEMO-0001 to Sahyog")
    rejected_group_id = created[0]["group_id"]
    status, rejected = api(
        "POST",
        f"/allocation-groups/{rejected_group_id}/reject",
        {"reason_code": "CAPACITY_FULL", "note": "Smoke reject before reallocation"},
        sahyog,
    )
    must(status, rejected, (200,), "Sahyog reject offer")
    assert rejected["status"] == "REJECTED"

    # 2) Reallocate the same items to Udaan and accept.
    re_match: dict[str, dict[str, Any]] = {}
    for item in (rice, dal):
        st, match = api(
            "POST",
            f"/donations/{demo_donation['id']}/matching-candidates",
            {"donation_item_id": item["id"], "max_results": 20, "include_ineligible": True},
            donor,
        )
        re_match[item["name"]] = must(st, match, (200,), f"re-match {item['name']}")
    udaan_rice = candidate_for(re_match["Vegetable Rice"], udaan_id, rice["id"])
    udaan_dal = candidate_for(re_match["Dal Tadka"], udaan_id, dal["id"])
    status, created2 = api(
        "POST",
        f"/donations/{demo_donation['id']}/allocations",
        {
            "splits": [
                {
                    "donation_item_id": rice["id"],
                    "ngo_id": udaan_id,
                    "capacity_window_id": udaan_rice["capacity_window_id"],
                    "unit_code": "SERVINGS",
                    "allocated_quantity": 80,
                },
                {
                    "donation_item_id": dal["id"],
                    "ngo_id": udaan_id,
                    "capacity_window_id": udaan_dal["capacity_window_id"],
                    "unit_code": "SERVINGS",
                    "allocated_quantity": 60,
                },
            ],
            "donor_confirmed": True,
        },
        donor,
    )
    must(status, created2, (201,), "reallocate RF-DEMO-0001 to Udaan")
    udaan_group_id = created2[0]["group_id"]

    # Donor adds DONOR_PREP, then Udaan accepts.
    status, prep = api(
        "POST",
        f"/allocation-groups/{udaan_group_id}/custody-checkpoints",
        {
            "stage": "DONOR_PREP",
            "temperature_c": 70.0,
            "reading_source": "MANUAL_PROBE",
            "packaging_condition": "SEALED",
            "notes": "Smoke donor prep reading",
        },
        donor,
    )
    must(status, prep, (200,), "donor prep checkpoint")
    status, accepted = api(
        "POST", f"/allocation-groups/{udaan_group_id}/accept", {}, udaan
    )
    accepted = must(status, accepted, (200,), "Udaan accept offer")
    assert accepted["status"] == "ACCEPTED"
    assert accepted["handover_pin"] is None and accepted["collector_token"] is None

    st, udaan_donation = api("GET", f"/donations/{demo_donation['id']}", auth=donor)
    udaan_donation = must(st, udaan_donation, (200,), "donor donation detail after accept")
    udaan_group = find_group(udaan_donation, udaan_group_id)
    pin = udaan_group["handover_pin"]
    token = udaan_group["collector_token"]
    assert pin and token, "Donor must see PIN and collector token after accept"
    print("PASS donor sees handover PIN and collector token")

    # 3) Public collector link and PIN verification.
    status, collector = request("GET", f"{API}/collector/{token}")
    collector = must(status, collector, (200,), "public collector link read")
    assert collector["pickup_address"] and "handover_pin" not in collector
    status, bad_pin = request(
        "POST",
        f"{API}/collector/{token}/handover-verify",
        {"handover_pin": "000000", "reading_source": "MANUAL_PROBE", "temperature_c": 68.0},
    )
    assert status == 403, f"wrong PIN should fail 403: {status} {bad_pin}"
    print("PASS wrong collector PIN rejected")
    status, collected = request(
        "POST",
        f"{API}/collector/{token}/handover-verify",
        {
            "handover_pin": pin,
            "temperature_c": 68.0,
            "reading_source": "MANUAL_PROBE",
            "packaging_condition": "INTACT",
        },
    )
    collected = must(status, collected, (200,), "public collector PIN verify")
    assert collected["status"] == "COLLECTED"

    # 4) Remaining custody stages, receipt, and shelter distribution report.
    status, transit = api(
        "POST",
        f"/allocation-groups/{udaan_group_id}/custody-checkpoints",
        {"stage": "TRANSPORT", "temperature_c": 66.0, "reading_source": "LOGGER"},
        udaan,
    )
    must(status, transit, (200,), "Udaan transport checkpoint")
    udaan_items = must(
        *api("GET", f"/allocation-groups/{udaan_group_id}", auth=udaan),
        (200,),
        "Udaan group detail",
    )["items"]
    received_quantities = {i["allocation_id"]: i["allocated_quantity"] for i in udaan_items}
    status, receipt = api(
        "POST",
        f"/allocation-groups/{udaan_group_id}/receipt",
        {
            "temperature_c": 65.0,
            "reading_source": "MANUAL_PROBE",
            "received_quantities": received_quantities,
            "notes": "Smoke receipt at shelter",
        },
        udaan,
    )
    receipt = must(status, receipt, (200,), "Udaan receipt")
    assert receipt["status"] == "RECEIVED"
    status, dist_cp = api(
        "POST",
        f"/allocation-groups/{udaan_group_id}/custody-checkpoints",
        {
            "stage": "DISTRIBUTION",
            "temperature_c": 62.0,
            "reading_source": "MANUAL_PROBE",
        },
        udaan,
    )
    must(status, dist_cp, (200,), "Udaan distribution checkpoint")
    status, shelter_reports = api(
        "POST",
        f"/allocation-groups/{udaan_group_id}/distribution-report",
        {
            "items": [
                {
                    "allocation_id": i["allocation_id"],
                    "distributed_quantity": i["allocated_quantity"],
                    "unaccounted_quantity": 0,
                }
                for i in udaan_items
            ],
            "distribution_location": "Udaan Foundation Shelter",
            "distributed_at": datetime.now(UTC).isoformat(),
            "disposition_code": "DISTRIBUTED_TO_BENEFICIARIES",
            "description": "Smoke shelter distribution report",
        },
        udaan,
    )
    shelter_reports = must(status, shelter_reports, (200, 201), "shelter distribution report")
    status, udaan_final = api("GET", f"/allocation-groups/{udaan_group_id}", auth=udaan)
    udaan_final = must(status, udaan_final, (200,), "Udaan final group")
    assert udaan_final["status"] == "DISTRIBUTED_REPORTED"
    verify_custody_stages(udaan_final, "Udaan shelter")

    # 5) Fresh donor-created donation, split, spoilage, Admin exception and disposal.
    status, locations = api("GET", "/locations", auth=donor)
    locations = must(status, locations, (200,), "donor locations")
    status, new_donation = api(
        "POST",
        "/donations",
        {
            "location_id": locations[0]["id"],
            "pickup_responsibility": "NGO_OWN",
            "donor_safety_confirmed": True,
            "good_samaritan_ack": True,
            "pickup_ready_from": (now + timedelta(minutes=10)).isoformat(),
            "pickup_deadline_at": (now + timedelta(hours=2, minutes=30)).isoformat(),
            "notes": "Phase 6 smoke donor-created donation",
            "items": [
                {
                    "name": "Phase 6 Smoke Hot Meal",
                    "food_category": "PREPARED_MEAL",
                    "dietary_type": "VEGETARIAN",
                    "allergen_tags": [],
                    "is_pre_packed": False,
                    "unit_code": "SERVINGS",
                    "quantity_offered": 60,
                    "thermal_regime": "HOT_HOLDING",
                    "temp_at_submission_c": 68.0,
                    "contamination_status": "NO_KNOWN_CONTAMINATION",
                    "prepared_at": (now - timedelta(minutes=15)).isoformat(),
                    "last_suitable_consumption_time": (now + timedelta(hours=2)).isoformat(),
                }
            ],
        },
        donor,
    )
    new_donation = must(status, new_donation, (201,), "donor create fresh donation")
    new_item = new_donation["items"][0]
    status, new_match = api(
        "POST",
        f"/donations/{new_donation['id']}/matching-candidates",
        {"donation_item_id": new_item["id"], "max_results": 20, "include_ineligible": True},
        donor,
    )
    new_match = must(status, new_match, (200,), "match fresh donation")
    sahyog_cand = candidate_for(new_match, sahyog_id, new_item["id"])
    status, spoil_created = api(
        "POST",
        f"/donations/{new_donation['id']}/allocations",
        {
            "splits": [
                {
                    "donation_item_id": new_item["id"],
                    "ngo_id": sahyog_id,
                    "capacity_window_id": sahyog_cand["capacity_window_id"],
                    "unit_code": "SERVINGS",
                    "allocated_quantity": 60,
                }
            ],
            "donor_confirmed": True,
        },
        donor,
    )
    spoil_created = must(status, spoil_created, (201,), "split fresh donation to Sahyog")
    spoil_group_id = spoil_created[0]["group_id"]
    status, spoil_accept = api(
        "POST", f"/allocation-groups/{spoil_group_id}/accept", {}, sahyog
    )
    must(status, spoil_accept, (200,), "Sahyog accept fresh donation")
    status, spoiled = api(
        "POST", f"/allocation-groups/{spoil_group_id}/spoilage", {}, sahyog
    )
    spoiled = must(status, spoiled, (200,), "Sahyog report spoilage")
    assert spoiled["status"] == "SPOILED_IN_TRANSIT"

    status, exceptions = api("GET", "/admin/exceptions", auth=admin)
    exceptions = must(status, exceptions, (200,), "admin exception queue")
    spoil_exc = next(
        e
        for e in exceptions
        if e["category"] == "COLD_CHAIN_SPOILAGE" and e["resource_id"] == spoil_group_id
    )
    assert spoil_exc["severity"] == "P0" and spoil_exc["status"] == "OPEN"
    status, disposed = api(
        "POST",
        f"/admin/allocations/{spoil_group_id}/disposal",
        {
            "method": "DISPOSED",
            "reason_code": "SAFETY_DISPOSAL",
            "notes": "Smoke witnessed safe disposal",
        },
        admin,
    )
    disposed = must(status, disposed, (200,), "admin verify disposal")
    assert disposed["status"] == "DISPOSED"
    status, resolved = api(
        "POST",
        f"/admin/exceptions/{spoil_exc['id']}/resolve",
        {
            "resolution_code": "SAFETY_DISPOSAL_COMPLETED",
            "resolution_notes": "Disposal witness confirmed and logged.",
        },
        admin,
    )
    resolved = must(status, resolved, (200,), "admin resolve spoilage exception")
    assert resolved["status"] == "RESOLVED"

    # 6) Community fridge offer and report with cold-chain custody stages.
    fridge_cand = candidate_for(match_results["Chilled Dessert Trays"], fridge_id, dessert["id"])
    status, fridge_created = api(
        "POST",
        f"/donations/{demo_donation['id']}/allocations",
        {
            "splits": [
                {
                    "donation_item_id": dessert["id"],
                    "ngo_id": fridge_id,
                    "capacity_window_id": fridge_cand["capacity_window_id"],
                    "unit_code": "SERVINGS",
                    "allocated_quantity": 50,
                }
            ],
            "donor_confirmed": True,
        },
        donor,
    )
    fridge_created = must(status, fridge_created, (201,), "split chilled dessert to Fridge")
    fridge_group_id = fridge_created[0]["group_id"]
    status, fridge_prep = api(
        "POST",
        f"/allocation-groups/{fridge_group_id}/custody-checkpoints",
        {
            "stage": "DONOR_PREP",
            "temperature_c": 4.0,
            "reading_source": "MANUAL_PROBE",
            "notes": "Chilled prep check",
        },
        donor,
    )
    must(status, fridge_prep, (200,), "fridge donor prep")
    status, fridge_accept = api(
        "POST", f"/allocation-groups/{fridge_group_id}/accept", {}, fridge
    )
    fridge_accept = must(status, fridge_accept, (200,), "Fridge accept offer")
    assert fridge_accept["status"] == "ACCEPTED"
    status, demo_after = api("GET", f"/donations/{demo_donation['id']}", auth=donor)
    demo_after = must(status, demo_after, (200,), "donor detail for fridge PIN")
    fridge_donor_group = find_group(demo_after, fridge_group_id)
    fridge_pin = fridge_donor_group["handover_pin"]
    fridge_token = fridge_donor_group["collector_token"]
    status, fridge_collected = request(
        "POST",
        f"{API}/collector/{fridge_token}/handover-verify",
        {
            "handover_pin": fridge_pin,
            "temperature_c": 4.2,
            "reading_source": "MANUAL_PROBE",
            "packaging_condition": "INTACT",
        },
    )
    fridge_collected = must(status, fridge_collected, (200,), "Fridge collector PIN verify")
    assert fridge_collected["status"] == "COLLECTED"
    status, fridge_transit = api(
        "POST",
        f"/allocation-groups/{fridge_group_id}/custody-checkpoints",
        {"stage": "TRANSPORT", "temperature_c": 4.0, "reading_source": "LOGGER"},
        fridge,
    )
    must(status, fridge_transit, (200,), "Fridge transport checkpoint")
    status, fridge_group_before = api(
        "GET", f"/allocation-groups/{fridge_group_id}", auth=fridge
    )
    fridge_group_before = must(status, fridge_group_before, (200,), "Fridge group detail")
    fridge_items = fridge_group_before["items"]
    status, fridge_receipt = api(
        "POST",
        f"/allocation-groups/{fridge_group_id}/receipt",
        {
            "temperature_c": 4.1,
            "reading_source": "MANUAL_PROBE",
            "received_quantities": {
                i["allocation_id"]: i["allocated_quantity"] for i in fridge_items
            },
            "notes": "Chilled stock received by fridge",
        },
        fridge,
    )
    must(status, fridge_receipt, (200,), "Fridge receipt")
    status, fridge_dist_cp = api(
        "POST",
        f"/allocation-groups/{fridge_group_id}/custody-checkpoints",
        {
            "stage": "DISTRIBUTION",
            "temperature_c": 4.2,
            "reading_source": "MANUAL_PROBE",
        },
        fridge,
    )
    must(status, fridge_dist_cp, (200,), "Fridge distribution checkpoint")
    status, fridge_reports = api(
        "POST",
        f"/allocation-groups/{fridge_group_id}/distribution-report",
        {
            "items": [
                {
                    "allocation_id": i["allocation_id"],
                    "distributed_quantity": i["allocated_quantity"],
                    "unaccounted_quantity": 0,
                }
                for i in fridge_items
            ],
            "distribution_location": "Jaipur Central Community Fridge",
            "distributed_at": datetime.now(UTC).isoformat(),
            "disposition_code": "DISTRIBUTED_TO_BENEFICIARIES",
            "description": "Smoke community fridge stock-in report",
            "fridge_stock_in_temp_c": 4.0,
            "fridge_cleared_qty": 50,
            "fridge_disposed_qty": 0,
        },
        fridge,
    )
    must(status, fridge_reports, (200, 201), "community fridge report")
    status, fridge_final = api("GET", f"/allocation-groups/{fridge_group_id}", auth=fridge)
    fridge_final = must(status, fridge_final, (200,), "Fridge final group")
    assert fridge_final["status"] == "DISTRIBUTED_REPORTED"
    verify_custody_stages(fridge_final, "Community Fridge")

    # 7) Admin evidence review for shelter and fridge reports.
    status, reports = api("GET", "/admin/reports", auth=admin)
    reports = must(status, reports, (200,), "admin reports list")
    reviewed = 0
    for group_id in (udaan_group_id, fridge_group_id):
        group_now = (
            udaan_final
            if group_id == udaan_group_id
            else fridge_final
        )
        for item in group_now["items"]:
            report_row = next(
                (
                    r
                    for r in reports
                    if r["allocation_id"] == item["allocation_id"]
                    and r["review_status"] == "SUBMITTED"
                ),
                None,
            )
            if report_row is None:
                continue
            st, rev = api(
                "POST",
                f"/admin/allocations/{item['allocation_id']}/evidence-review",
                {"decision": "REVIEWED", "notes": "Phase 6 smoke evidence review"},
                admin,
            )
            rev = must(st, rev, (200,), "admin evidence review")
            assert rev["review_status"] == "REVIEWED"
            reviewed += 1
    assert reviewed >= 3, f"expected at least 3 reviewed reports, got {reviewed}"

    # 8) Notifications and audit trail.
    status, udaan_notifs = api("GET", "/notifications", auth=udaan)
    udaan_notifs = must(status, udaan_notifs, (200,), "Udaan notifications")
    assert any(n["event_type"] == "ALLOCATION_OFFERED" for n in udaan_notifs)
    status, audits = api("GET", "/admin/audit-logs?limit=1", auth=admin)
    # Some deployments return a list, others a paginated object; both are valid if 200.
    must(status, audits, (200,), "admin audit logs")
    status, audit_items = api("GET", "/admin/audit-logs", auth=admin)
    audit_items = must(status, audit_items, (200,), "admin audit logs full")
    actions = {row["action"] for row in audit_items.get("items", audit_items)}
    for action in (
        "ALLOCATION_CREATED",
        "COLLECTOR_HANDOVER_PIN_VERIFIED",
        "DISTRIBUTION_REPORT_SUBMITTED",
        "ALLOCATION_MARKED_SPOILED",
        "ALLOCATION_DISPOSAL_VERIFIED",
        "EXCEPTION_RESOLVED",
    ):
        assert action in actions, f"missing audit action {action}"
    print("PASS admin audit trail contains lifecycle actions")
    print("PHASE 6 LIVE SMOKE PASSED")


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        print(f"PHASE 6 LIVE SMOKE FAILED: {exc}", file=sys.stderr)
        raise
