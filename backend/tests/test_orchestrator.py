import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.core import orchestrator


class OrchestratorTests(unittest.IsolatedAsyncioTestCase):
    async def test_online_mode_without_key_reports_configuration(self):
        fake_settings = SimpleNamespace(
            gemini_api_key="",
            gemini_model="gemini-test",
            ollama_model="qwen-test",
        )
        with patch.object(orchestrator, "settings", fake_settings):
            result = await orchestrator.generate_response("hello", mode="online")
        self.assertEqual(result["provider"], "gemini_not_configured")

    async def test_hybrid_uses_local_when_gemini_key_is_missing(self):
        fake_settings = SimpleNamespace(
            gemini_api_key="",
            gemini_model="gemini-test",
            ollama_model="qwen-test",
        )
        with patch.object(orchestrator, "settings", fake_settings), patch.object(
            orchestrator, "generate_local_response", new=AsyncMock(return_value="local reply")
        ):
            result = await orchestrator.generate_response("hello", mode="hybrid")
        self.assertEqual(result["assistant_response"], "local reply")
        self.assertEqual(result["provider"], "ollama_fallback")

    async def test_local_mode_uses_ollama(self):
        fake_settings = SimpleNamespace(
            gemini_api_key="",
            gemini_model="gemini-test",
            ollama_model="qwen-test",
        )
        with patch.object(orchestrator, "settings", fake_settings), patch.object(
            orchestrator, "generate_local_response", new=AsyncMock(return_value="Qwen reply")
        ):
            result = await orchestrator.generate_response("hello", mode="local")
        self.assertEqual(result["assistant_response"], "Qwen reply")
        self.assertEqual(result["provider"], "ollama")


if __name__ == "__main__":
    unittest.main()
