import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from app.core import orchestrator


def fake_settings(key=""):
    return SimpleNamespace(
        anthropic_api_key=key, anthropic_model="claude-test", ollama_model="qwen-test",
        claude_first_token_timeout=0.5, claude_cooldown_seconds=60,
    )


async def gather(stream):
    return [item async for item in stream]


def claude_stream(*chunks, fail=None):
    async def generator(*args, **kwargs):
        if fail:
            raise fail
        for chunk in chunks:
            yield chunk
    return generator


def local_stream(*chunks):
    async def generator(*args, **kwargs):
        for chunk in chunks:
            yield chunk
    return generator


class CompleteResponseTests(unittest.IsolatedAsyncioTestCase):
    async def test_online_mode_without_key_reports_configuration(self):
        with patch.object(orchestrator, "settings", fake_settings()):
            result = await orchestrator.generate_response("hello", mode="online")
        self.assertEqual(result["provider"], "claude_not_configured")
        self.assertFalse(result["sent_online"])

    async def test_hybrid_uses_local_when_key_is_missing(self):
        with patch.object(orchestrator, "settings", fake_settings()), patch.object(
            orchestrator, "generate_local_response", new=AsyncMock(return_value="local reply")
        ):
            result = await orchestrator.generate_response("hello", mode="hybrid")
        self.assertEqual(result["assistant_response"], "local reply")
        self.assertEqual(result["provider"], "ollama_fallback")

    async def test_local_mode_uses_ollama(self):
        with patch.object(orchestrator, "settings", fake_settings()), patch.object(
            orchestrator, "generate_local_response", new=AsyncMock(return_value="Qwen reply")
        ):
            result = await orchestrator.generate_response("hello", mode="local")
        self.assertEqual(result["provider"], "ollama")

    async def test_online_mode_with_key_uses_claude(self):
        with patch.object(orchestrator, "settings", fake_settings("sk")), patch.object(
            orchestrator, "generate_online_response", new=AsyncMock(return_value="Claude reply")
        ):
            result = await orchestrator.generate_response("hello", mode="online")
        self.assertEqual(result["provider"], "claude")
        self.assertTrue(result["sent_online"])


class StreamingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        orchestrator._claude_retry_at = 0.0

    async def test_claude_stream_is_marked_as_sent_online(self):
        with patch.object(orchestrator, "settings", fake_settings("sk")), patch.object(
            orchestrator, "generate_online_response_stream", claude_stream("Hi", " there")
        ):
            items = await gather(orchestrator.stream_response("hello", "hybrid", []))
        self.assertEqual(items[0]["provider"], "claude")
        self.assertTrue(items[0]["sent_online"])
        self.assertEqual("".join(i["text"] for i in items if i["type"] == "token"), "Hi there")
        self.assertEqual(items[-1]["type"], "done")

    async def test_hybrid_falls_back_to_local_when_claude_fails(self):
        error = orchestrator.ClaudeAPIError("Claude is overloaded or temporarily unavailable.")
        with patch.object(orchestrator, "settings", fake_settings("sk")), patch.object(
            orchestrator, "generate_online_response_stream", claude_stream(fail=error)
        ), patch.object(orchestrator, "generate_local_response_stream", local_stream("Local answer")):
            items = await gather(orchestrator.stream_response("hello", "hybrid", []))
        self.assertEqual(items[0]["provider"], "ollama_fallback")
        self.assertFalse(items[0]["sent_online"])
        self.assertIn("overloaded", items[0]["fallback_reason"])
        self.assertEqual(items[1]["text"], "Local answer")

    async def test_cooldown_skips_claude_after_a_failure(self):
        error = orchestrator.ClaudeAPIError("down")
        with patch.object(orchestrator, "settings", fake_settings("sk")), patch.object(
            orchestrator, "generate_online_response_stream", claude_stream(fail=error)
        ), patch.object(orchestrator, "generate_local_response_stream", local_stream("L")):
            await gather(orchestrator.stream_response("one", "hybrid", []))
        called = []

        def spy(*args, **kwargs):
            called.append(1)
            return claude_stream("never")()

        with patch.object(orchestrator, "settings", fake_settings("sk")), patch.object(
            orchestrator, "generate_online_response_stream", spy
        ), patch.object(orchestrator, "generate_local_response_stream", local_stream("L")):
            items = await gather(orchestrator.stream_response("two", "hybrid", []))
        self.assertEqual(called, [])
        self.assertIn("recently", items[0]["fallback_reason"])

    async def test_online_mode_reports_error_instead_of_switching(self):
        error = orchestrator.ClaudeAPIError("Your Anthropic credit balance is too low.")
        with patch.object(orchestrator, "settings", fake_settings("sk")), patch.object(
            orchestrator, "generate_online_response_stream", claude_stream(fail=error)
        ):
            items = await gather(orchestrator.stream_response("hello", "online", []))
        self.assertEqual(items[-1]["type"], "error")
        self.assertIn("credit balance", items[-1]["message"])

    async def test_web_question_uses_search_and_returns_sources(self):
        def searching(message, history=None, found=None, context=None):
            async def generator():
                found["sources"] = {"https://example.com/w": "Weather site"}
                yield "It is sunny."
            return generator()

        with patch.object(orchestrator, "settings", fake_settings("sk")), patch.object(
            orchestrator, "generate_online_response_stream", searching
        ):
            items = await gather(orchestrator.stream_response("what is the weather today", "hybrid", [], web=True))
        self.assertEqual(items[0]["provider"], "claude_search")
        sources = next(i for i in items if i["type"] == "sources")
        self.assertEqual(sources["sources"][0]["url"], "https://example.com/w")

    async def test_local_mode_never_sends_online(self):
        with patch.object(orchestrator, "settings", fake_settings("sk")), patch.object(
            orchestrator, "generate_local_response_stream", local_stream("x")
        ):
            items = await gather(orchestrator.stream_response("hello", "local", []))
        self.assertFalse(items[0]["sent_online"])


if __name__ == "__main__":
    unittest.main()
