import unittest

from app.database import memory, records
from helpers import DatabaseTestCase


class UserTests(DatabaseTestCase):
    def test_duplicate_email_rejected(self):
        self.make_user("a@example.com")
        with self.assertRaises(ValueError):
            self.make_user("A@example.com")

    def test_password_is_stored_hashed(self):
        user = self.make_user()
        row = records.get_user_by_email(user["email"])
        self.assertNotEqual(row["password_hash"], "password123")
        self.assertNotIn("password_hash", records.get_user(user["id"]))


class TaskTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.user = self.make_user()["id"]

    def test_task_lifecycle(self):
        task = records.add_task(self.user, "  Buy   milk ", "2026-12-08T17:00")
        self.assertEqual(task["title"], "Buy milk")
        self.assertEqual(task["status"], "open")
        done = records.update_task(self.user, task["id"], status="done")
        self.assertEqual(done["status"], "done")
        self.assertEqual(records.list_tasks(self.user, "open"), [])
        self.assertTrue(records.delete_task(self.user, task["id"]))
        self.assertEqual(records.list_tasks(self.user), [])
        # Deleted tasks stay as markers so other devices can learn about it.
        self.assertIsNotNone(records.get_task(self.user, task["id"], include_deleted=True)["deleted_at"])

    def test_invalid_input(self):
        with self.assertRaises(ValueError):
            records.add_task(self.user, "   ")
        task = records.add_task(self.user, "x")
        with self.assertRaises(ValueError):
            records.update_task(self.user, task["id"], status="finished")

    def test_find_by_words(self):
        records.add_task(self.user, "Buy milk")
        records.add_task(self.user, "Call Amma")
        self.assertEqual([t["title"] for t in records.find_tasks(self.user, "milk")], ["Buy milk"])
        self.assertEqual(records.find_tasks(self.user, "zzz"), [])

    def test_users_cannot_see_each_others_data(self):
        other = self.make_user("b@example.com")["id"]
        task = records.add_task(self.user, "private")
        records.add_note(self.user, "secret note")
        self.assertEqual(records.list_tasks(other), [])
        self.assertEqual(records.list_notes(other), [])
        self.assertIsNone(records.update_task(other, task["id"], title="hacked"))
        self.assertFalse(records.delete_task(other, task["id"]))


class NoteTests(DatabaseTestCase):
    def test_note_title_comes_from_text(self):
        user = self.make_user()["id"]
        note = records.add_note(user, "The exam is on Friday at nine")
        self.assertTrue(note["title"].startswith("The exam is on Friday"))
        updated = records.update_note(user, note["id"], content="Moved to Monday")
        self.assertEqual(updated["content"], "Moved to Monday")
        with self.assertRaises(ValueError):
            records.add_note(user, "  ")


class PreferenceAndHistoryTests(DatabaseTestCase):
    def test_history_preference(self):
        user = self.make_user()["id"]
        self.assertTrue(records.history_enabled(user))
        records.set_preference(user, "save_history", "false")
        self.assertFalse(records.history_enabled(user))

    def test_conversation_ownership_and_clear(self):
        first, second = self.make_user()["id"], self.make_user("b@example.com")["id"]
        a = memory.create_conversation(user_id=first)
        memory.create_conversation(user_id=second)
        self.assertTrue(memory.conversation_exists(a, first))
        self.assertFalse(memory.conversation_exists(a, second))
        self.assertFalse(memory.delete_conversation(a, second))
        self.assertEqual(len(memory.get_all_conversations(user_id=first)), 1)
        self.assertEqual(memory.delete_all_conversations(first), 1)
        self.assertEqual(len(memory.get_all_conversations(user_id=second)), 1)

    def test_old_conversations_are_claimed_by_first_user(self):
        legacy = memory.create_conversation()  # saved before accounts existed
        user = self.make_user()["id"]
        records.claim_legacy_data(user)
        self.assertTrue(memory.conversation_exists(legacy, user))


class SyncTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.user = self.make_user()["id"]

    def test_new_record_from_another_device_is_applied(self):
        result = records.apply_remote(self.user, "task", {
            "id": "android-1", "title": "From phone", "status": "open",
            "updated_at": "2026-12-07T10:00:00Z",
        })
        self.assertEqual(result["result"], "applied")
        self.assertEqual(records.get_task(self.user, "android-1")["title"], "From phone")

    def test_newer_edit_wins_and_older_edit_conflicts(self):
        records.apply_remote(self.user, "note", {"id": "n1", "title": "A", "content": "one", "updated_at": "2026-12-07T10:00:00Z"})
        newer = records.apply_remote(self.user, "note", {"id": "n1", "title": "A", "content": "two", "updated_at": "2026-12-07T11:00:00Z"})
        self.assertEqual(newer["result"], "applied")
        older = records.apply_remote(self.user, "note", {"id": "n1", "title": "A", "content": "stale", "updated_at": "2026-12-07T09:00:00Z"})
        self.assertEqual(older["result"], "conflict")
        self.assertEqual(older["server"]["content"], "two")
        self.assertEqual(records.get_note(self.user, "n1")["content"], "two")

    def test_remote_delete_is_synced(self):
        records.apply_remote(self.user, "task", {"id": "t1", "title": "x", "updated_at": "2026-12-07T10:00:00Z"})
        records.apply_remote(self.user, "task", {"id": "t1", "title": "x", "deleted": True, "updated_at": "2026-12-07T10:05:00Z"})
        self.assertIsNone(records.get_task(self.user, "t1"))

    def test_changes_since_includes_deleted_records(self):
        task = records.add_task(self.user, "x")
        cutoff = records.now()
        records.delete_task(self.user, task["id"])
        changes = records.changes_since(self.user, cutoff)
        self.assertEqual([t["id"] for t in changes["tasks"]], [task["id"]])
        self.assertIsNotNone(changes["tasks"][0]["deleted_at"])
        self.assertEqual(records.changes_since(self.user, records.now())["tasks"], [])

    def test_cannot_overwrite_another_users_record(self):
        other = self.make_user("b@example.com")["id"]
        records.apply_remote(other, "task", {"id": "shared-id", "title": "theirs", "updated_at": "2026-12-07T10:00:00Z"})
        with self.assertRaises(ValueError):
            records.apply_remote(self.user, "task", {"id": "shared-id", "title": "mine", "updated_at": "2026-12-07T12:00:00Z"})

    def test_bad_records_are_rejected(self):
        for record in ({}, {"id": "x"}, {"id": "x", "updated_at": "not a date"},
                       {"id": "x", "title": "t", "status": "weird", "updated_at": "2026-12-07T10:00:00Z"}):
            with self.assertRaises(ValueError):
                records.apply_remote(self.user, "task", record)
        with self.assertRaises(ValueError):
            records.apply_remote(self.user, "event", {"id": "x"})


class EvaluationFigureTests(DatabaseTestCase):
    def test_action_summary(self):
        user = self.make_user()["id"]
        for status in ("success", "success", "success", "failed", "rejected"):
            records.log_action(user, "demo", status)
        summary = records.action_summary()
        self.assertEqual(summary["task_success_rate"], 75.0)
        self.assertEqual(summary["rejected_unauthorized"], 1)
        self.assertEqual(len(records.list_actions(user)), 5)

    def test_latency_summary(self):
        user = self.make_user()["id"]
        for value in (100, 200, 300, 400, 1000):
            records.record_metric(user, "direct", "automation", value, value)
        records.record_metric(user, "online", "claude", 800, 1500, ok=False)
        summary = records.latency_summary()
        self.assertEqual(summary["direct"]["requests"], 5)
        self.assertEqual(summary["direct"]["total_avg_ms"], 400.0)
        self.assertEqual(summary["direct"]["total_p50_ms"], 300.0)
        self.assertEqual(summary["online"]["failures"], 1)


if __name__ == "__main__":
    unittest.main()
