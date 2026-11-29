import itertools

from app.services import negotiation as engine
from app.services.ai import fallback

from .conftest import ARJUN, PRIYA, as_user, jpeg_bytes

CLOUD = "I want to start a cloud kitchen in Bengaluru with a budget of ₹40,000."


def test_health_and_seed(client):
    assert client.get("/api/health").json()["ai_enabled"] is False
    assert len(client.get("/api/users").json()) >= 10
    listings = client.get("/api/listings").json()
    assert len(listings) >= 50
    assert all(l["media"] for l in listings)


def test_listing_parser_example():
    p = fallback.parse_listing_text(
        "I own a commercial kitchen in Bengaluru. It is operational from 8 AM to 2 PM. "
        "The kitchen is available after 3 PM. I want to rent it for ₹1,500 per day."
    )
    assert p["category"] == "commercial_kitchen"
    assert p["price_amount"] == 1500 and p["price_unit"] == "day"
    assert p["availability"]["start"] == "15:00"
    assert p["operating_hours"] == {"start": "08:00", "end": "14:00"}
    assert "location" not in p  # never invent an area


def test_requirement_parser():
    r = fallback.parse_requirement(CLOUD)
    assert r["budget"] == 40000
    assert r["categories"] == ["commercial_kitchen", "cold_storage", "kitchen_equipment", "delivery"]


def test_hindi_requirement():
    r = fallback.parse_requirement("मुझे कोरमंगला में रसोई चाहिए, बजट ₹20,000")
    assert r["categories"] == ["commercial_kitchen"] and r["location"] == "Koramangala" and r["budget"] == 20000


def test_search_returns_media_and_reasons(client):
    res = client.post("/api/search", json={"text": "I need a commercial kitchen in Koramangala"}).json()
    assert res["results"]
    top = res["results"][0]
    assert top["listing"]["category"] == "commercial_kitchen" and top["listing"]["media"] and top["reasons"]
    assert "min_price" not in top["listing"]


def test_fusion_bundle_uses_real_listings(client):
    r = client.post("/api/fusion/generate", json={"text": CLOUD, "period_days": 10}, headers=ARJUN)
    assert r.status_code == 201, r.text
    b = r.json()
    assert len(b["items"]) == 4 and not b["details"]["gaps"]
    assert b["estimated_total"] == 38000 and b["details"]["budget_difference"] == 2000
    ids = {l["id"] for l in client.get("/api/listings").json()}
    assert all(i["listing"]["id"] in ids for i in b["items"])
    assert b["status"] == "proposed"
    sent = client.post(f"/api/fusion/bundles/{b['id']}/enquire", headers=ARJUN).json()
    assert sent["status"] == "enquiries_sent" and all(i["enquiry_status"] == "pending" for i in sent["items"])


def test_fusion_reports_gaps_and_tight_budget(client):
    b = client.post("/api/fusion/generate", json={"text": CLOUD, "budget": 5000}, headers=ARJUN).json()
    assert b["estimated_total"] > 5000 and b["details"]["budget_difference"] < 0


def test_negotiation_enforces_bounds_and_human_approval(client):
    enq = next(e for e in client.get("/api/enquiries", headers=ARJUN).json() if e["listing_name"].startswith("Spice Route"))
    n = client.post(
        "/api/negotiations",
        json={"enquiry_id": enq["id"], "buyer_maximum": 15000, "period_days": 10},
        headers=ARJUN,
    ).json()
    assert n["asking_price"] == 18000 and n["seller_minimum"] == 14000
    assert client.post(f"/api/negotiations/{n['id']}/offer", json={"amount": 15500}, headers=ARJUN).status_code == 422
    done = client.post(f"/api/negotiations/{n['id']}/auto-run", headers=ARJUN).json()
    assert done["status"] == "proposed_agreement" and 14000 <= done["proposed_price"] <= 15000
    assert all(o["amount"] <= 15000 for o in done["offers"] if o["by"] == "buyer")
    assert all(o["amount"] >= 14000 for o in done["offers"] if o["by"] == "seller")

    seller = as_user(4)
    one = client.post(f"/api/negotiations/{n['id']}/approve", headers=ARJUN).json()
    assert one["status"] == "proposed_agreement" and not one["binding"]
    two = client.post(f"/api/negotiations/{n['id']}/approve", headers=seller).json()
    assert two["status"] == "confirmed" and two["binding"]


def test_negotiation_other_user_forbidden(client):
    enq = client.get("/api/enquiries", headers=ARJUN).json()[0]
    n = client.post("/api/negotiations", json={"enquiry_id": enq["id"], "buyer_maximum": 9000}, headers=ARJUN).json()
    assert client.get(f"/api/negotiations/{n['id']}", headers=as_user(8)).status_code == 403


def test_engine_never_crosses_limits():
    for asking, floor, cap in itertools.product([10000, 18000, 25050], [6000, 14000], [5000, 9000, 14000, 20000]):
        if floor > asking:
            continue
        for k in range(4):
            offer = engine.buyer_offer(k, 4, asking, cap)
            assert offer <= cap
            action, amount = engine.seller_decision(offer, k, 4, asking, floor)
            assert amount >= floor
            if action == "accept":
                assert floor <= amount <= cap


def test_upload_validation_and_ownership(client):
    listing = client.post("/api/listings", headers=PRIYA).json()
    lid = listing["id"]
    ok = client.post(f"/api/listings/{lid}/media/images", files=[("files", ("a.jpg", jpeg_bytes(), "image/jpeg"))], headers=PRIYA)
    assert ok.status_code == 201
    media = ok.json()["uploaded"][0]
    assert "storage" not in str(media) and media["url"].startswith("/api/media/")
    assert client.get(media["url"].replace("/api", "/api")).status_code == 200

    fake = client.post(f"/api/listings/{lid}/media/images", files=[("files", ("evil.jpg", b"MZ\x90\x00not an image", "image/jpeg"))], headers=PRIYA)
    assert fake.status_code == 415
    big = client.post(f"/api/listings/{lid}/media/images", files=[("files", ("big.jpg", jpeg_bytes() + b"0" * 1_100_000, "image/jpeg"))], headers=PRIYA)
    assert big.status_code == 413
    vid = client.post(f"/api/listings/{lid}/media/video", files=[("file", ("c.mp4", b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64, "video/mp4"))], headers=PRIYA)
    assert vid.status_code == 201

    assert client.post(f"/api/listings/{lid}/media/images", files=[("files", ("a.jpg", jpeg_bytes(), "image/jpeg"))], headers=ARJUN).status_code == 403
    assert client.delete(f"/api/media/{media['id']}", headers=ARJUN).status_code == 403
    assert client.delete(f"/api/media/{media['id']}", headers=PRIYA).status_code == 204


def test_listing_draft_to_publish(client):
    lid = client.post("/api/listings", headers=PRIYA).json()["id"]
    client.post(f"/api/listings/{lid}/media/images", files=[("files", ("a.jpg", jpeg_bytes(), "image/jpeg"))], headers=PRIYA)
    draft = client.post(
        "/api/ai/listing-draft",
        json={"listing_id": lid, "transcript": "I have a commercial kitchen in Koramangala available after 3 PM for ₹1,500 per day"},
        headers=PRIYA,
    ).json()
    assert draft["fields"]["category"] == "commercial_kitchen"
    assert "availability" in draft["missing_fields"]  # end time was never stated
    assert draft["media_insights"][0]["simulated"] is True  # no AI key: honest fallback

    assert client.post(f"/api/listings/{lid}/publish", json={"confirm": False}, headers=PRIYA).status_code == 422
    assert client.post(f"/api/listings/{lid}/publish", json={"confirm": True}, headers=PRIYA).status_code == 422
    f = draft["fields"]
    client.put(f"/api/listings/{lid}", json={**{k: f[k] for k in ("name", "category", "location", "price_amount", "price_unit")}, "availability": {"start": "15:00", "end": "22:00"}}, headers=PRIYA)
    assert client.post(f"/api/listings/{lid}/publish", json={"confirm": True}, headers=PRIYA).json()["published"] is True
    assert client.get(f"/api/listings/{lid}").status_code == 200


def test_drafts_hidden_from_others(client):
    lid = client.post("/api/listings", headers=PRIYA).json()["id"]
    assert client.get(f"/api/listings/{lid}").status_code == 404
    assert client.get(f"/api/listings/{lid}", headers=PRIYA).status_code == 200


def test_inventory_detects_idle_window(client):
    inv = client.get("/api/inventory", headers=PRIYA).json()
    kitchen = next(i for i in inv["items"] if i["name"] == "Priya's Cloud Kitchen")
    assert kitchen["suggestion"]["availability"]["start"] == "15:00" and kitchen["suggestion"]["availability"]["end"] == "20:00"
    draft = client.post(f"/api/inventory/{kitchen['resource_id']}/draft", headers=PRIYA).json()
    assert draft["published"] is False


def test_demand_radar(client):
    d = client.get("/api/demand?category=commercial_kitchen").json()
    assert d["synthetic"] and d["series"] and d["forecast_cards"]
    assert any(o["category"] == "commercial_kitchen" for o in d["opportunities"][:5])


def test_enquiry_lifecycle(client):
    target = client.post("/api/search", json={"text": "commercial kitchen Koramangala"}).json()["results"][0]["listing"]
    e = client.post("/api/enquiries", json={"listing_id": target["id"], "requirement": "trial"}, headers=ARJUN).json()
    assert e["status"] == "pending"
    owner = as_user(target["owner"]["id"])
    assert client.patch(f"/api/enquiries/{e['id']}/status", json={"status": "accepted"}, headers=ARJUN).status_code == 403
    assert client.patch(f"/api/enquiries/{e['id']}/status", json={"status": "accepted"}, headers=owner).json()["status"] == "accepted"
