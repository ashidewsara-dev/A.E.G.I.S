import asyncio
import json
import httpx
import pytest

from app.automation import actions
from app.core.config import config
from app.core.orchestrator import Orchestrator
from app.database.repositories import repo
from app.services import local_ai, openai_ai


def ask(o, text):
    async def run():
        return [e async for e in o.respond(text)]
    return asyncio.run(run())


def ollama(reply="local answer"):
    def handler(request):
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen2.5:1.5b"}]})
        lines = [{"message": {"content": reply}}, {"done": True}]
        return httpx.Response(200, text="\n".join(json.dumps(x) for x in lines))
    return httpx.MockTransport(handler)


def openai(status=200, text="cloud answer"):
    def handler(request):
        assert request.url.path == "/v1/responses"
        events = [{"type": "response.output_text.delta", "delta": text}, {"type": "response.completed"}]
        return httpx.Response(status, text="".join(f"data: {json.dumps(e)}\n\n" for e in events))
    return httpx.MockTransport(handler)


@pytest.fixture(autouse=True)
def providers(monkeypatch):
    monkeypatch.setattr(config, "openai_api_key", "test-key")
    monkeypatch.setattr(openai_ai, "transport", openai())
    monkeypatch.setattr(local_ai, "transport", ollama())


def test_online_answer():
    final = ask(Orchestrator(), "Explain recursion")[-1]
    assert (final["provider"], final["text"], final["notice"]) == ("openai", "cloud answer", "")


@pytest.mark.parametrize("status", [429, 500, 503])
def test_hybrid_falls_back(monkeypatch, status):
    monkeypatch.setattr(openai_ai, "transport", openai(status))
    final = ask(Orchestrator(), "Explain recursion")[-1]
    assert final["provider"] == "ollama" and final["notice"]


def test_bad_key_is_reported_not_hidden(monkeypatch):
    monkeypatch.setattr(openai_ai, "transport", openai(401))
    final = ask(Orchestrator(), "Explain recursion")[-1]
    assert final["error"] and "key" in final["text"]


def test_online_mode_never_falls_back(monkeypatch):
    repo.save_settings({"ai_mode": "online"})
    monkeypatch.setattr(openai_ai, "transport", openai(500))
    assert ask(Orchestrator(), "Explain recursion")[-1]["error"]


def test_local_mode_never_calls_openai(monkeypatch):
    repo.save_settings({"ai_mode": "local"})

    def forbidden(_):
        raise AssertionError("online request in local mode")
    monkeypatch.setattr(openai_ai, "transport", httpx.MockTransport(forbidden))
    assert ask(Orchestrator(), "Explain recursion")[-1]["provider"] == "ollama"


def test_context_is_sent_and_history_can_be_disabled():
    o = Orchestrator()
    ask(o, "My name is Alex")
    ask(o, "What did I say?")
    assert len(o.context.items) == 4 and len(repo.messages(o.conversation_id)) == 4
    repo.save_settings({"history_enabled": False})
    repo.clear_conversations()
    o2 = Orchestrator()
    ask(o2, "secret thing")
    assert repo.conversations() == []


def test_note_delete_needs_confirmation():
    o = Orchestrator()
    ask(o, "Remember that the demo is on Friday")
    assert "confirm" in ask(o, "Delete this note")[-1]["text"]
    assert len(repo.notes()) == 1
    ask(o, "confirm")
    assert repo.notes() == []


def test_cancel_and_abandoned_confirmation():
    o = Orchestrator()
    ask(o, "Remember that A")
    ask(o, "Delete this note")
    ask(o, "cancel")
    ask(o, "Delete this note")
    ask(o, "what time is it")
    ask(o, "confirm")  # nothing pending any more
    assert len(repo.notes()) == 1


def test_task_flow():
    o = Orchestrator()
    ask(o, "Add a high priority task to write my assignment tomorrow")
    assert repo.tasks("pending")[0].priority == "high"
    ask(o, "Mark my assignment as completed")
    assert repo.tasks("pending") == [] and len(repo.tasks("completed")) == 1


def test_automation_is_allow_listed(monkeypatch):
    opened = []
    monkeypatch.setattr(actions.webbrowser, "open", lambda url: opened.append(url) or True)
    o = Orchestrator()
    ask(o, "Search Google for a & b")
    assert opened == ["https://www.google.com/search?q=a+%26+b"]
    assert ask(o, "Open powershell")[-1]["error"]
    assert "confirm" in ask(o, "Open example.com")[-1]["text"] and len(opened) == 1
    ask(o, "yes")
    assert opened[-1] == "https://example.com"
    with pytest.raises(actions.ActionError):
        actions.run("shell", "del *")
    assert repo.action_logs()[0]["status"] == "success"


@pytest.mark.parametrize("text", ["Add a note, buy milk.", "I want to add a note that buy milk",
                                  "add buy milk to my notes", "Add an note buy milk"])
def test_note_phrasings_really_save(text):
    final = ask(Orchestrator(), text)[-1]
    assert final["provider"] == "system" and "buy milk" in repo.notes()[0].content


@pytest.mark.parametrize("kind", ["note", "task"])
def test_bare_command_asks_then_saves(kind):
    o = Orchestrator()
    assert "What should" in ask(o, f"Can you add a new {kind} for me")[-1]["text"]
    assert repo.notes() == [] and repo.tasks() == []
    ask(o, "Finish the report.")
    rows = repo.notes() if kind == "note" else repo.tasks()
    assert rows[0].title == "Finish the report"


def test_bare_command_can_be_cancelled():
    o = Orchestrator()
    ask(o, "add a note")
    ask(o, "cancel")
    assert repo.notes() == []


@pytest.mark.parametrize("text", ["Can you add notes for me?", "Uh, add a knot about myself.", "Add a notch"])
def test_heard_requests_ask_for_content(text):
    assert "What should the note say" in ask(Orchestrator(), text)[-1]["text"]


@pytest.mark.parametrize("text", ["Add a knot to buy milk.", "and note that I have a party at 7 p.m."])
def test_misheard_note_is_saved(text):
    ask(Orchestrator(), text)
    assert len(repo.notes()) == 1


@pytest.mark.parametrize("text", ["include that I have a party on 31st December", "Please could you write this in the notes"])
def test_ai_cannot_claim_a_save(text):
    final = ask(Orchestrator(), text)[-1]
    assert final["provider"] == "system" and "haven't saved" in final["text"] and repo.notes() == []


def test_questions_about_notes_still_reach_ai():
    assert ask(Orchestrator(), "How do I add a note in Java?")[-1]["provider"] == "openai"


@pytest.mark.parametrize("heard,shown", [("Add a new knot.", "Add a new note."), ("At a knot", "add a note"),
                                         ("Open my knots", "Open my notes"), ("How do I tie a knot?", "How do I tie a knot?")])
def test_mishearing_is_corrected(heard, shown):
    from app.core.intent import fix_mishearing
    assert fix_mishearing(heard) == shown


@pytest.fixture
def web(monkeypatch):
    opened = []
    monkeypatch.setattr(actions.webbrowser, "open", lambda url: opened.append(url) or True)
    return opened


@pytest.mark.parametrize("text,part", [
    ("Open Google and search for images of cats", "udm=2&q=cats"),
    ("open google and search for images", "images.google.com"),
    ("Open Edge and search for Python tutorials", "search?q=Python+tutorials"),
])
def test_browser_searches(web, text, part):
    ask(Orchestrator(), text)
    assert part in web[-1]


@pytest.fixture
def phone(monkeypatch):
    sent = []
    monkeypatch.setattr(actions, "contacts", lambda: {"kasun": "94771234567"})
    monkeypatch.setattr(actions, "contacts_problem", lambda: "")
    monkeypatch.setattr(actions, "send_whatsapp", lambda n, m: sent.append((n, m)) or "sent")
    return sent


def wait_for_send():
    import threading
    for t in threading.enumerate():
        if t is not threading.current_thread() and t.daemon:
            t.join(0.2)


@pytest.mark.parametrize("text", [
    "Send a message to Kasun saying I will be late.", "Open WhatsApp and send a message to Kasun, I will be late",
    "open what's up and message Kasun saying I will be late", "send I will be late to Kasun on WhatsApp"])
def test_whatsapp_needs_confirmation(phone, text):
    o = Orchestrator()
    assert "Do you want me to send" in ask(o, text)[-1]["text"]
    assert phone == []
    ask(o, "confirm")
    wait_for_send()
    assert phone == [("94771234567", "I will be late")]


def test_whatsapp_step_by_step_and_cancel(phone):
    o = Orchestrator()
    assert "Who" in ask(o, "Open WhatsApp and send a message")[-1]["text"]
    assert "What should" in ask(o, "Kasun")[-1]["text"]
    assert "confirm" in ask(o, "See you at 7")[-1]["text"]
    ask(o, "cancel")
    assert phone == []


def test_whatsapp_unknown_contact(phone):
    assert "no number" in ask(Orchestrator(), "message Amal saying hi")[-1]["text"]


def test_whatsapp_with_the_message(phone):
    reply = ask(Orchestrator(), "Open WhatsApp and send the message to Kasun.")[-1]
    assert reply["provider"] == "system" and "What should" in reply["text"]


@pytest.mark.parametrize("text", ["Open WhatsApp and send hi to personal notes.",
                                  "open whatsapp and send hi message to personal notes"])
def test_whatsapp_send_x_to_name(phone, monkeypatch, text):
    monkeypatch.setattr(actions, "contacts", lambda: {"personal notes": "94771234567"})
    o = Orchestrator()
    assert "Do you want me to send" in ask(o, text)[-1]["text"]
    ask(o, "confirm")
    wait_for_send()
    assert phone == [("94771234567", "hi")]


def test_whatsapp_keeps_message_while_asking_who(phone):
    o = Orchestrator()
    assert "Who" in ask(o, "open whatsapp and send hi")[-1]["text"]
    assert "hi" in ask(o, "Kasun")[-1]["text"]


def test_chat_then_sinhala_message(phone):
    o = Orchestrator()
    assert "ඒක තමා" in ask(o, "Open Kasun chat and send a message in Sinhala ඒක තමා")[-1]["text"]
    ask(o, "confirm")
    wait_for_send()
    assert phone == [("94771234567", "ඒක තමා")]


def test_ai_understands_new_phrasing_but_still_confirms(monkeypatch, phone):
    monkeypatch.setattr(openai_ai, "transport", openai(text=json.dumps(
        {"intent": "whatsapp_send", "args": {"who": "Kasun", "message": "running late"}})))
    reply = ask(Orchestrator(), "could you let Kasun know on whatsapp that I'm running late")[-1]
    assert reply["provider"] == "system" and reply["confirmation_id"] and phone == []


@pytest.mark.parametrize("reply", ['{"intent": "shell", "args": {"cmd": "del"}}', '{"intent": "confirm"}',
                                   '{"intent": "open", "args": {}}', "not json", "[1]"])
def test_ai_cannot_invent_actions(monkeypatch, reply):
    from app.core import ai_intent
    assert ai_intent.parse(reply) is None


def test_local_numbers_and_broken_contact_file(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "data_dir", tmp_path)
    (tmp_path / "contacts.json").write_text('{"Kume NIBM": "077 123 4567"}', encoding="utf-8")
    assert actions.contacts() == {"kume nibm": "94771234567"}
    assert Orchestrator()._contact("kumi nibm") == ("kume nibm", "94771234567")
    (tmp_path / "contacts.json").write_text('{"a": "1",}', encoding="utf-8")
    assert "formatting mistake" in actions.contacts_problem()


@pytest.fixture
def apps(monkeypatch):
    from app.services import processes
    closed = []
    rows = [{"name": "chrome", "memory_mb": 900, "processes": 8, "has_window": True},
            {"name": "code", "memory_mb": 600, "processes": 5, "has_window": True},
            {"name": "spotify", "memory_mb": 300, "processes": 3, "has_window": True}]
    monkeypatch.setattr(processes, "listing", lambda limit=8: rows[:limit])
    monkeypatch.setattr(processes, "find", lambda s: {"vs code": "code", "spotify": "spotify"}.get(s.lower()))
    monkeypatch.setattr(processes, "close", lambda n, force=False: closed.append((n, force)) or (True, f"Closed {n}."))
    monkeypatch.setattr(processes, "unload_local_models", lambda: 1)
    return closed


@pytest.mark.parametrize("text", ["Optimize my RAM", "free up memory", "speed up my laptop"])
def test_optimize_asks_and_spares_the_browser(apps, text):
    o = Orchestrator()
    reply = ask(o, text)[-1]
    assert "code (600 MB)" in reply["text"] and "chrome" not in reply["text"] and apps == []
    ask(o, "confirm")
    assert apps == [("code", False), ("spotify", False)]


@pytest.mark.parametrize("text,force", [("Close Spotify", False), ("force close spotify", True),
                                        ("stop the spotify process", False)])
def test_close_needs_confirmation(apps, text, force):
    o = Orchestrator()
    assert ask(o, text)[-1]["confirmation_id"] and apps == []
    ask(o, "confirm")
    assert apps == [("spotify", force)]


def test_close_unknown_or_protected(apps):
    assert ask(Orchestrator(), "kill explorer")[-1]["error"] and apps == []


def test_real_process_list_never_offers_protected_programs():
    from app.services import processes
    assert not {r["name"] for r in processes.listing(100)} & processes.PROTECTED
    assert processes.close("explorer", True)[0] is False
