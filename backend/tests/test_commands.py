import unittest

from app.automation.commands import detect_command, handle_message
from app.automation.personal import detect_personal
from app.database import records
from helpers import DatabaseTestCase


class DetectionTests(unittest.TestCase):
    def action(self, text):
        found = detect_command(text)
        return found["action"] if found else None

    def test_task_phrases(self):
        self.assertEqual(self.action("Add a task to buy milk"), "task_add")
        self.assertEqual(self.action("create task finish the report tomorrow at 5 pm"), "task_add")
        self.assertEqual(self.action("what are my tasks?"), "task_list")
        self.assertEqual(self.action("mark buy milk as done"), "task_done")
        self.assertEqual(self.action("complete task buy milk"), "task_done")
        self.assertEqual(self.action("delete task buy milk"), "task_delete")

    def test_note_phrases(self):
        self.assertEqual(self.action("Take a note that the exam is on Friday"), "note_add")
        self.assertEqual(self.action("make a note: call the bank"), "note_add")
        self.assertEqual(self.action("what are my notes"), "note_list")
        self.assertEqual(self.action("delete note exam"), "note_delete")

    def test_note_keeps_original_spelling(self):
        self.assertEqual(
            detect_personal("Take a note that Kamal's number is 0771234567")["target"],
            "Kamal's number is 0771234567",
        )

    def test_ordinary_chat_is_not_hijacked(self):
        for text in (
            "What is the capital of France?",
            "write down a poem about cats",
            "complete the following sentence: the sky is",
            "tell me a joke",
            "how do I finish a marathon",
        ):
            self.assertIsNone(detect_command(text), text)

    def test_reminders_still_work(self):
        self.assertEqual(self.action("remind me to call Amma at 5 pm"), "reminder_add")


class HandleMessageTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.user = self.make_user()["id"]

    def say(self, text):
        return handle_message(text, self.user)

    def test_task_flow(self):
        self.assertIn("Added the task Buy milk", self.say("add a task to buy milk")["answer"])
        self.assertIn("1 open task", self.say("what are my tasks")["answer"])
        self.assertIn("Marked Buy milk as done", self.say("mark buy milk as done")["answer"])
        self.assertIn("no open tasks", self.say("what are my tasks")["answer"])

    def test_task_with_due_time(self):
        reply = self.say("add task submit the form tomorrow at 5 pm")["answer"]
        self.assertIn("tomorrow at 5:00 PM", reply)
        task = records.list_tasks(self.user)[0]
        self.assertEqual(task["title"], "Submit the form")
        self.assertTrue(task["due_at"].endswith("T17:00"))

    def test_note_flow(self):
        self.say("take a note that the exam is on Friday")
        self.assertIn("1 note", self.say("what are my notes")["answer"])
        self.assertEqual(len(records.list_notes(self.user)), 1)

    def test_deleting_asks_first_and_yes_confirms(self):
        self.say("add a task to buy milk")
        asked = self.say("delete task buy milk")
        self.assertEqual(asked["status"], "confirmation_requested")
        self.assertEqual(len(records.list_tasks(self.user)), 1)  # nothing deleted yet
        done = self.say("yes")
        self.assertEqual(done["status"], "success")
        self.assertEqual(records.list_tasks(self.user), [])

    def test_no_cancels(self):
        self.say("add a task to buy milk")
        self.say("delete task buy milk")
        self.assertEqual(self.say("no")["status"], "cancelled")
        self.assertEqual(len(records.list_tasks(self.user)), 1)

    def test_other_message_drops_the_question(self):
        self.say("add a task to buy milk")
        self.say("delete task buy milk")
        self.assertIsNone(self.say("what is the weather like"))
        self.assertIsNone(self.say("yes"))  # the old question is gone
        self.assertEqual(len(records.list_tasks(self.user)), 1)

    def test_lock_needs_confirmation(self):
        self.assertEqual(self.say("lock the computer")["status"], "confirmation_requested")
        self.assertEqual(self.say("no")["status"], "cancelled")

    def test_yes_without_question_is_ordinary_chat(self):
        self.assertIsNone(self.say("yes"))

    def test_actions_are_logged(self):
        self.say("add a task to buy milk")
        self.say("delete task buy milk")
        self.say("yes")
        statuses = [(a["action_name"], a["status"]) for a in records.list_actions(self.user)]
        self.assertIn(("task_add", "success"), statuses)
        self.assertIn(("task_delete", "confirmation_requested"), statuses)
        self.assertIn(("task_delete", "success"), statuses)

    def test_failed_action_is_reported_and_logged(self):
        # Opening a folder needs Windows, so on other systems it fails safely.
        import os
        if os.name == "nt":
            self.skipTest("Windows can really open the folder")
        self.say("volume up")
        result = records.list_actions(self.user)[0]
        self.assertEqual(result["status"], "failed")


if __name__ == "__main__":
    unittest.main()
