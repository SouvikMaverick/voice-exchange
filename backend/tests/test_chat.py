from .conftest import ARJUN, PRIYA, as_user, jpeg_bytes


def say(client, headers, text, session=None, files=None):
    data = {"text": text}
    if session:
        data["session_id"] = session
    r = client.post("/api/chat/message", data=data, files=files, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()


def kinds(res):
    return [b["type"] for b in res["blocks"]]


def test_voice_listing_flow_asks_then_publishes_only_after_yes(client):
    r = say(client, PRIYA, "I have a commercial kitchen in Koramangala available after 3 PM for 1500 per day")
    sid = r["session_id"]
    assert "draft" in kinds(r) and r["pending"] is None
    assert "until what time" in r["reply"].lower()

    r = say(client, PRIYA, "10 PM", sid)
    assert r["pending"]["type"] == "publish_listing"
    draft = r["blocks"][0]["listing"]
    assert draft["published"] is False
    assert draft["availability"]["start"] == "15:00" and draft["availability"]["end"] == "22:00"
    assert draft["price_amount"] == 1500 and draft["location"] == "Koramangala"
    assert client.get(f"/api/listings/{draft['id']}").status_code == 404  # still private

    r = say(client, PRIYA, "yes publish it", sid)
    assert "listings" in kinds(r)
    assert client.get(f"/api/listings/{draft['id']}").json()["published"] is True


def test_yes_with_changes_is_not_a_confirmation(client):
    r = say(client, PRIYA, "I have a warehouse in Whitefield from 9 AM to 6 PM at 30000 per month")
    sid = r["session_id"]
    assert r["pending"]["type"] == "publish_listing"
    r = say(client, PRIYA, "yes but make it 2500 per day", sid)
    assert r["pending"] is None or r["pending"]["type"] == "publish_listing"
    listing_id = r["blocks"][0]["listing"]["id"]
    assert client.get(f"/api/listings/{listing_id}").status_code == 404  # not published


def test_photo_in_chat_attaches_to_draft(client):
    r = say(client, PRIYA, "", files=[("files", ("a.jpg", jpeg_bytes(), "image/jpeg"))])
    draft = r["blocks"][0]
    assert len(draft["listing"]["media"]) == 1
    assert draft["insights"][0]["simulated"] is True  # no AI key in tests
    assert "can't analyse" in r["reply"]
    r = say(client, PRIYA, "cancel", r["session_id"])
    assert "discarded" in r["reply"]


def test_bundle_negotiation_and_two_party_approval(client):
    r = say(client, ARJUN, "I want to start a cloud kitchen in Bengaluru with a budget of ₹40,000")
    sid = r["session_id"]
    bundle = r["blocks"][0]["bundle"]
    assert bundle["estimated_total"] == 38000 and len(bundle["items"]) == 4
    assert r["pending"]["type"] == "send_bundle_enquiries"

    r = say(client, ARJUN, "yes", sid)
    assert all(i["enquiry_status"] == "pending" for i in r["blocks"][0]["bundle"]["items"])

    r = say(client, ARJUN, "Negotiate the Spice Route kitchen, my max is ₹15,000 for 10 days", sid)
    neg = r["blocks"][0]["negotiation"]
    assert neg["status"] == "proposed_agreement" and 14000 <= neg["proposed_price"] <= 15000
    assert r["pending"]["type"] == "approve_agreement"

    r = say(client, ARJUN, "approve", sid)
    assert "switch_user" in kinds(r)
    assert r["blocks"][0]["negotiation"]["status"] == "proposed_agreement"  # one side only

    seller = as_user(4)
    r = say(client, seller, "is anything waiting for my approval?")
    assert r["pending"]["type"] == "approve_agreement"
    r = say(client, seller, "yes", r["session_id"])
    assert r["blocks"][0]["negotiation"]["status"] == "confirmed"


def test_negotiation_asks_for_max_when_missing(client):
    r = say(client, ARJUN, "Find cold storage near HSR Layout")
    sid = r["session_id"]
    assert "listings" in kinds(r)
    r = say(client, ARJUN, "negotiate the first one", sid)
    assert "most you'd pay" in r["reply"]
    r = say(client, ARJUN, "9000", sid)
    assert "negotiation" in kinds(r)
    assert all(o["amount"] <= 9000 for o in r["blocks"][0]["negotiation"]["offers"] if o["by"] == "buyer")


def test_idle_capacity_then_draft_needs_publish_confirmation(client):
    r = say(client, PRIYA, "what capacity of mine is sitting idle?")
    sid = r["session_id"]
    assert "inventory" in kinds(r) and r["pending"]["type"] == "create_idle_draft"
    r = say(client, PRIYA, "yes", sid)
    assert r["pending"]["type"] == "publish_listing"
    assert r["blocks"][0]["listing"]["published"] is False


def test_demand_and_hindi_search(client):
    r = say(client, ARJUN, "where is demand growing for commercial kitchens?")
    assert "demand" in kinds(r) and "synthetic" in r["reply"].lower()
    r = say(client, ARJUN, "मुझे कोरमंगला में रसोई चाहिए")
    assert "listings" in kinds(r)
    assert r["blocks"][0]["items"][0]["listing"]["category"] == "commercial_kitchen"


def test_confirm_endpoint_matches_pending_id(client):
    r = say(client, ARJUN, "Find a commercial kitchen in Indiranagar")
    r = say(client, ARJUN, "send an enquiry to the first one", r["session_id"])
    assert r["pending"]["type"] == "send_enquiry"
    sid, aid = r["session_id"], r["pending"]["id"]
    bad = client.post("/api/chat/confirm", json={"session_id": sid, "action_id": "nope", "decision": "confirm"}, headers=ARJUN)
    assert bad.status_code == 409
    ok = client.post("/api/chat/confirm", json={"session_id": sid, "action_id": aid, "decision": "confirm"}, headers=ARJUN)
    assert ok.status_code == 200 and "Enquiry sent" in ok.json()["reply"]


def test_question_about_attached_media_is_not_a_listing(client):
    r = say(client, PRIYA, "list all the items on this shelf", files=[("files", ("shelf.jpg", jpeg_bytes(), "image/jpeg"))])
    sid = r["session_id"]
    assert "draft" not in kinds(r) and "Gemini" in r["reply"]  # no AI key in tests: says so honestly
    r = say(client, PRIYA, "how many bottles are there?", sid)
    assert "draft" not in kinds(r) and "Gemini" in r["reply"]  # follow-up still refers to the earlier media
    r = say(client, PRIYA, "turn this into a listing", sid)
    assert "draft" in kinds(r)


def test_language_detection_and_hindi_confirmation(client):
    from app.services.chat import detect_language

    assert detect_language("मुझे रसोई चाहिए") == "hi"
    assert detect_language("mujhe kitchen chahiye") == "hi"
    assert detect_language("I want a kitchen in Koramangala") == "en"
    assert detect_language("yes", "hi") == "hi"  # short replies keep the conversation language

    r = say(client, PRIYA, "I have a warehouse in Hebbal from 9 AM to 6 PM at 30000 rupees per month")
    assert r["lang"] == "en-IN" and r["pending"]["type"] == "publish_listing"
    r = say(client, PRIYA, "हाँ", r["session_id"])
    assert r["lang"] == "hi-IN" and "listings" in kinds(r)  # Devanagari yes confirms
