"""Calls the API functions directly: login, tasks, notes, sync, settings and chat."""

import json
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException

from app.api import auth, chat, deps, insights, notes, sync, tasks
from app.core import security
from app.database import memory, records
from helpers import DatabaseTestCase


def request(token=None, path="/api/test", method="GET"):
    headers = {"authorization": f"Bearer {token}"} if token else {}
    return SimpleNamespace(headers=headers, method=method, url=SimpleNamespace(path=path), client=SimpleNamespace(host="127.0.0.1"))


def creds(email="owner@example.com", password="password123", **extra):
    return auth.Credentials(email=email, password=password, **extra)


class ApiTestCase(DatabaseTestCase, unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        super().setUp()
        deps._local_user = None
        deps._last_rejected_log.clear()
        security._failures.clear()
        chat._temporary.clear()

    async def sign_in(self, email="owner@example.com"):
        if records.count_users() == 0:
            session = await auth.register(creds(email, device_id="laptop-1"), request())
        else:
            session = await auth.login(creds(email), request())
        user = deps.require_user(request(session["token"]))
        return session, user


class AuthTests(ApiTestCase):
    async def test_first_account_then_registration_closes(self):
        self.assertEqual((await auth.auth_status())["has_users"], False)
        session = await auth.register(creds(device_id="laptop-1", device_name="HP EliteBook"), request())
        self.assertEqual(session["user"]["email"], "owner@example.com")
        self.assertEqual(records.list_devices(session["user"]["id"])[0]["name"], "HP EliteBook")
        with self.assertRaises(HTTPException) as closed:
            await auth.register(creds("intruder@example.com"), request())
        self.assertEqual(closed.exception.status_code, 403)
        # A signed-in user may add another account (for example for family).
        second = await auth.register(creds("second@example.com"), request(session["token"]))
        self.assertEqual(second["user"]["email"], "second@example.com")

    async def test_weak_password_and_bad_email(self):
        for bad in (creds(password="short"), creds(email="not-an-email")):
            with self.assertRaises(HTTPException) as caught:
                await auth.register(bad, request())
            self.assertEqual(caught.exception.status_code, 400)
        self.assertEqual(records.count_users(), 0)

    async def test_login_success_and_failure_are_logged(self):
        await self.sign_in()
        with self.assertRaises(HTTPException) as wrong:
            await auth.login(creds(password="wrong-password"), request())
        self.assertEqual(wrong.exception.status_code, 401)
        self.assertEqual(wrong.exception.detail, "Wrong email or password.")
        with self.assertRaises(HTTPException):
            await auth.login(creds("ghost@example.com"), request())  # same message for unknown email
        self.assertGreaterEqual(records.action_summary()["rejected_unauthorized"], 2)

    async def test_too_many_failures_lock_the_login(self):
        await self.sign_in()
        for _ in range(security.MAX_FAILURES):
            with self.assertRaises(HTTPException):
                await auth.login(creds(password="nope-nope"), request())
        with self.assertRaises(HTTPException) as blocked:
            await auth.login(creds(), request())  # even the right password is refused for now
        self.assertEqual(blocked.exception.status_code, 429)

    async def test_protected_routes_reject_missing_or_forged_tokens(self):
        session, _ = await self.sign_in()
        for token in (None, "garbage", session["token"][:-3] + "abc"):
            with self.assertRaises(HTTPException) as caught:
                deps.require_user(request(token))
            self.assertEqual(caught.exception.status_code, 401)
        self.assertGreaterEqual(records.action_summary()["rejected_unauthorized"], 1)

    async def test_token_for_deleted_user_is_rejected(self):
        ghost = security.create_token(999)
        with self.assertRaises(HTTPException):
            deps.require_user(request(ghost))

    async def test_auth_can_be_switched_off_for_local_experiments(self):
        off = SimpleNamespace(require_auth=False)
        with patch.object(deps, "settings", off):
            user = deps.require_user(request())
            self.assertEqual(user["email"], deps.LOCAL_EMAIL)
            self.assertEqual(deps.require_user(request())["id"], user["id"])

    async def test_me_lists_devices_and_preferences(self):
        session, user = await self.sign_in()
        info = await auth.me(user)
        self.assertEqual(info["user"]["email"], "owner@example.com")
        self.assertEqual(info["preferences"]["save_history"], "true")


class TaskAndNoteApiTests(ApiTestCase):
    async def test_task_crud_through_the_api(self):
        _, user = await self.sign_in()
        listed = await tasks.create_task(tasks.TaskIn(title="Buy milk", due_at=datetime(2026, 12, 8, 17, 0)), user)
        task = listed["tasks"][0]
        self.assertEqual(task["due_at"], "2026-12-08T17:00")
        listed = await tasks.change_task(task["id"], tasks.TaskPatch(status="done"), user)
        self.assertEqual(listed["tasks"][0]["status"], "done")
        listed = await tasks.change_task(task["id"], tasks.TaskPatch(clear_due=True), user)
        self.assertIsNone(listed["tasks"][0]["due_at"])
        listed = await tasks.remove_task(task["id"], user)
        self.assertEqual(listed["tasks"], [])
        with self.assertRaises(HTTPException) as missing:
            await tasks.remove_task(task["id"], user)
        self.assertEqual(missing.exception.status_code, 404)

    async def test_other_account_gets_404_not_the_data(self):
        _, owner = await self.sign_in()
        listed = await tasks.create_task(tasks.TaskIn(title="Private"), owner)
        other = records.get_user(self.make_user("other@example.com")["id"])
        with self.assertRaises(HTTPException) as caught:
            await tasks.change_task(listed["tasks"][0]["id"], tasks.TaskPatch(title="Hacked"), other)
        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual((await tasks.get_tasks(other))["tasks"], [])

    async def test_note_crud_through_the_api(self):
        _, user = await self.sign_in()
        listed = await notes.create_note(notes.NoteIn(content="The exam is on Friday"), user)
        note = listed["notes"][0]
        listed = await notes.change_note(note["id"], notes.NotePatch(content="Moved to Monday"), user)
        self.assertEqual(listed["notes"][0]["content"], "Moved to Monday")
        with self.assertRaises(HTTPException) as empty:
            await notes.create_note(notes.NoteIn(content="  "), user)
        self.assertEqual(empty.exception.status_code, 400)
        self.assertEqual((await notes.remove_note(note["id"], user))["notes"], [])


class SyncAndSettingsApiTests(ApiTestCase):
    async def test_push_reports_conflicts_and_errors(self):
        _, user = await self.sign_in()
        body = sync.PushBody(
            tasks=[
                {"id": "p1", "title": "Phone task", "updated_at": "2026-12-07T10:00:00Z"},
                {"id": "bad", "title": "No time"},
            ],
            notes=[{"id": "n1", "title": "Note", "content": "x", "updated_at": "2026-12-07T10:00:00Z"}],
        )
        first = await sync.sync_push(body, user)
        self.assertEqual([r["result"] for r in first["results"]], ["applied", "error", "applied"])
        stale = sync.PushBody(tasks=[{"id": "p1", "title": "Old edit", "updated_at": "2026-12-07T08:00:00Z"}])
        again = await sync.sync_push(stale, user)
        self.assertEqual(again["conflicts"], 1)
        changes = await sync.sync_changes(None, user)
        self.assertEqual([t["id"] for t in changes["tasks"]], ["p1"])
        self.assertEqual(changes["tasks"][0]["title"], "Phone task")

    async def test_settings_validation(self):
        _, user = await self.sign_in()
        updated = await insights.put_setting(insights.PreferenceIn(key="save_history", value="false"), user)
        self.assertEqual(updated["preferences"]["save_history"], "false")
        for key, value in (("save_history", "maybe"), ("api_key", "x")):
            with self.assertRaises(HTTPException):
                await insights.put_setting(insights.PreferenceIn(key=key, value=value), user)

    async def test_evaluation_summary(self):
        _, user = await self.sign_in()
        records.record_metric(user["id"], "direct", "automation", 5, 5)
        summary = await insights.evaluation(user)
        self.assertIn("direct", summary["latency"])
        self.assertIn("task_success_rate", summary["actions"])


async def drain(response):
    return [json.loads(chunk[6:]) async for chunk in response.body_iterator if chunk.startswith("data: ")]


def fake_ai(*texts, sent_online=False):
    async def generator(message, mode, history, web=False, context=None):
        yield {"type": "meta", "provider": "claude" if sent_online else "ollama", "mode": mode, "sent_online": sent_online}
        for text in texts:
            yield {"type": "token", "text": text}
        yield {"type": "done"}
    return generator


class ChatApiTests(ApiTestCase):
    async def test_command_is_answered_directly_and_saved(self):
        _, user = await self.sign_in()
        events = await drain(await chat.chat_stream(chat.ChatRequest(message="add a task to buy milk"), user))
        meta = next(e for e in events if e["type"] == "meta")
        self.assertEqual(meta["provider"], "automation")
        self.assertFalse(meta["sent_online"])
        self.assertEqual(records.list_tasks(user["id"])[0]["title"], "Buy milk")
        conversation = events[0]["conversation_id"]
        saved = memory.get_conversation_messages(conversation)
        self.assertEqual([m["role"] for m in saved], ["user", "assistant"])
        self.assertIn("direct", records.latency_summary())

    async def test_ai_answer_streams_and_is_marked_online(self):
        _, user = await self.sign_in()
        with patch.object(chat, "stream_response", fake_ai("Hello", " world", sent_online=True)):
            events = await drain(await chat.chat_stream(chat.ChatRequest(message="tell me something"), user))
        self.assertTrue(next(e for e in events if e["type"] == "meta")["sent_online"])
        saved = memory.get_conversation_messages(events[0]["conversation_id"])
        self.assertEqual(saved[-1]["content"], "Hello world")
        self.assertIn("online", records.latency_summary())

    async def test_turning_history_off_saves_nothing(self):
        _, user = await self.sign_in()
        records.set_preference(user["id"], "save_history", "false")
        with patch.object(chat, "stream_response", fake_ai("One")):
            first = await drain(await chat.chat_stream(chat.ChatRequest(message="first question"), user))
        cid = first[0]["conversation_id"]
        self.assertTrue(cid.startswith("temp-"))
        self.assertFalse(first[0]["history_saved"])
        seen = {}

        async def spy(message, mode, history, web=False, context=None):
            seen["history"] = history
            yield {"type": "done"}

        with patch.object(chat, "stream_response", spy):
            await drain(await chat.chat_stream(chat.ChatRequest(message="second", conversation_id=cid), user))
        self.assertEqual([m["content"] for m in seen["history"]], ["first question", "One"])  # short-term memory only
        self.assertEqual(memory.get_all_conversations(user_id=user["id"]), [])

    async def test_conversations_are_private_and_can_be_cleared(self):
        _, owner = await self.sign_in()
        with patch.object(chat, "stream_response", fake_ai("Hi")):
            first = await drain(await chat.chat_stream(chat.ChatRequest(message="hello"), owner))
        cid = first[0]["conversation_id"]
        other = records.get_user(self.make_user("other@example.com")["id"])
        with self.assertRaises(HTTPException) as caught:
            await chat.retrieve_conversation(cid, other)
        self.assertEqual(caught.exception.status_code, 404)
        with self.assertRaises(HTTPException):
            await chat.chat_stream(chat.ChatRequest(message="hi", conversation_id=cid), other)
        self.assertEqual((await chat.list_conversations(50, owner))["total"], 1)
        self.assertEqual((await chat.remove_all_conversations(owner))["removed"], 1)
        self.assertEqual((await chat.list_conversations(50, owner))["total"], 0)

    async def test_failed_ai_is_recorded_as_a_failure(self):
        _, user = await self.sign_in()

        async def failing(message, mode, history, web=False, context=None):
            yield {"type": "meta", "provider": "claude_error", "mode": mode, "sent_online": False}
            yield {"type": "error", "message": "Claude is not available."}

        with patch.object(chat, "stream_response", failing):
            await drain(await chat.chat_stream(chat.ChatRequest(message="hello", mode="online"), user))
        self.assertEqual(records.latency_summary()["other"]["failures"], 1)

    async def test_sensitive_voice_command_needs_yes(self):
        _, user = await self.sign_in()
        records.add_task(user["id"], "Buy milk")
        first = await drain(await chat.chat_stream(chat.ChatRequest(message="delete task buy milk"), user))
        self.assertEqual(next(e for e in first if e["type"] == "meta")["status"], "confirmation_requested")
        self.assertEqual(len(records.list_tasks(user["id"])), 1)
        cid = first[0]["conversation_id"]
        second = await drain(await chat.chat_stream(chat.ChatRequest(message="yes", conversation_id=cid), user))
        self.assertEqual(next(e for e in second if e["type"] == "meta")["status"], "success")
        self.assertEqual(records.list_tasks(user["id"]), [])


if __name__ == "__main__":
    unittest.main()
