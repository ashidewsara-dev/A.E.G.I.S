import pytest
from fastapi.testclient import TestClient

from app import mobile
from app.database.repositories import repo
from app.services import pairing


@pytest.fixture
def phone():
    pairing.forget_all()
    mobile.sessions.clear()
    with TestClient(mobile.app, client=("192.168.43.10", 5000)) as c:
        yield c


def paired(phone):
    token = phone.post("/m/pair", json={"code": pairing.new_code(), "name": "test"}).json()["token"]
    phone.headers["X-Aegis-Device"] = token
    return phone


def test_everything_needs_pairing(phone):
    for path in ("/m/notes", "/m/tasks", "/m/system"):
        assert phone.get(path).status_code == 401
    assert phone.post("/m/command", json={"text": "lock my computer"}).status_code == 401


def test_laptop_only_routes_are_not_exposed(phone):
    paired(phone)
    for path in ("/api/settings", "/api/history", "/docs", "/"):
        assert phone.get(path).status_code == 404


def test_code_is_single_use_and_guessing_is_limited(phone):
    code = pairing.new_code()
    wrong = "000000" if code != "000000" else "111111"
    for _ in range(5):
        assert phone.post("/m/pair", json={"code": wrong}).status_code == 403
    assert phone.post("/m/pair", json={"code": code}).status_code == 403
    code = pairing.new_code()
    assert phone.post("/m/pair", json={"code": code}).status_code == 200
    assert phone.post("/m/pair", json={"code": code}).status_code == 403


def test_public_addresses_are_refused():
    with TestClient(mobile.app, client=("8.8.8.8", 1)) as c:
        assert c.get("/m/ping").status_code == 403


def test_command_confirmation_and_sync(phone):
    paired(phone)
    assert phone.post("/m/command", json={"text": "add a note buy milk"}).json()["text"] == "Note saved: buy milk"
    note = phone.get("/m/notes").json()[0]
    assert repo.notes()[0].note_id == note["note_id"]  # same database as the laptop
    ask = phone.post("/m/command", json={"text": "delete this note"}).json()
    assert ask["confirmation_id"]
    phone.post("/m/confirm", json={"confirmation_id": ask["confirmation_id"], "approve": True})
    assert repo.notes() == []


def test_edit_conflict(phone):
    paired(phone)
    note = phone.post("/m/notes", json={"title": "a", "content": "b"}).json()
    url, body = f"/m/notes/{note['note_id']}", {"title": "new", "content": "b"}
    assert phone.put(url, params={"base": "2000-01-01T00:00:00"}, json=body).status_code == 409
    assert phone.put(url, params={"base": note["updated_at"]}, json=body).status_code == 200


def test_phone_changes_refresh_dashboard(phone, monkeypatch):
    seen = []
    monkeypatch.setattr(mobile.hub, "publish", lambda kind, **data: seen.append((kind, data.get("what"))))
    paired(phone).post("/m/notes", json={"title": "a", "content": "b"})
    assert ("changed", "notes") in seen
