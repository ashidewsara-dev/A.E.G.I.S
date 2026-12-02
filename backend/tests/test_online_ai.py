import unittest

from app.services.online_ai import _build_interaction_history, _extract_output_text


class GeminiPayloadTests(unittest.TestCase):
    def test_history_converts_roles_to_interaction_steps(self):
        history = [
            {"role": "user", "content": "My favourite colour is violet."},
            {"role": "assistant", "content": "I will remember that."},
        ]
        steps = _build_interaction_history(history, "What is my favourite colour?")

        self.assertEqual([step["type"] for step in steps], [
            "user_input", "model_output", "user_input"
        ])
        self.assertEqual(
            steps[-1]["content"][0]["text"],
            "What is my favourite colour?",
        )

    def test_extracts_final_model_text(self):
        payload = {
            "steps": [
                {"type": "user_input", "content": [{"type": "text", "text": "Hello"}]},
                {"type": "model_output", "content": [{"type": "text", "text": "Hello from Gemini."}]},
            ]
        }
        self.assertEqual(_extract_output_text(payload), "Hello from Gemini.")

    def test_empty_output_is_empty(self):
        self.assertEqual(_extract_output_text({"steps": []}), "")


if __name__ == "__main__":
    unittest.main()
