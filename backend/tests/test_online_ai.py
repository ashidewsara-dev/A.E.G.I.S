"""Claude provider: message building, streaming, errors and web search sources."""

import json
import unittest
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import patch

from app.services import online_ai
from app.services.online_ai import ClaudeAPIError, _build_messages


def sse(*events):
    lines = []
    for event in events:
        lines += [f"event: {event['type']}", "data: " + json.dumps(event), ""]
    return lines


def text_delta(text, index=0):
    return {"type": "content_block_delta", "index": index, "delta": {"type": "text_delta", "text": text}}


def text_start(index=0):
    return {"type": "content_block_start", "index": index, "content_block": {"type": "text", "text": ""}}


class FakeResponse:
    def __init__(self, lines, status=200, body=b""):
        self._lines, self.status_code, self._body = lines, status, body
        self.is_error = status >= 400

    async def aiter_lines(self):
        for line in self._lines:
            yield line

    async def aread(self):
        return self._body


class FakeClient:
    def __init__(self, response):
        self.response, self.sent = response, None

    @asynccontextmanager
    async def stream(self, method, url, headers=None, json=None, timeout=None):
        self.sent = {"method": method, "url": url, "headers": headers, "json": json}
        yield self.response


FAKE_SETTINGS = SimpleNamespace(
    anthropic_api_key="sk-test", anthropic_model="claude-test", anthropic_api_url="https://example/v1/messages",
    anthropic_version="2023-06-01", claude_timeout_seconds=5, claude_max_output_tokens=300,
    claude_web_search_max_uses=2, chat_history_messages=6, chat_history_chars_per_message=600,
)


async def collect(response, **kwargs):
    client = FakeClient(response)
    chunks = []
    with patch.object(online_ai, "settings", FAKE_SETTINGS), patch.object(online_ai, "get_client", lambda: client):
        try:
            async for chunk in online_ai.generate_online_response_stream("hello", [], context="", **kwargs):
                chunks.append(chunk)
        finally:
            collect.client = client
    return chunks


class MessageBuildingTests(unittest.TestCase):
    def build(self, history, current="now"):
        with patch.object(online_ai, "settings", FAKE_SETTINGS):
            return _build_messages(history, current)

    def test_history_then_current_message(self):
        messages = self.build([
            {"role": "user", "content": "My favourite colour is violet."},
            {"role": "assistant", "content": "Noted."},
        ], "What is my favourite colour?")
        self.assertEqual([m["role"] for m in messages], ["user", "assistant", "user"])
        self.assertEqual(messages[-1]["content"], "What is my favourite colour?")

    def test_leading_assistant_turn_is_dropped(self):
        messages = self.build([{"role": "assistant", "content": "old"}, {"role": "user", "content": "hi"}], "again")
        self.assertEqual(messages[0]["role"], "user")

    def test_same_role_neighbours_are_merged(self):
        messages = self.build([{"role": "user", "content": "one"}, {"role": "user", "content": "two"}], "three")
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["content"], "one\ntwo\nthree")

    def test_empty_history(self):
        self.assertEqual(self.build(None, "hello"), [{"role": "user", "content": "hello"}])


class StreamingTests(unittest.IsolatedAsyncioTestCase):
    async def test_text_is_streamed_in_order(self):
        lines = sse(
            {"type": "message_start", "message": {}}, text_start(), text_delta("Hello"), text_delta(" there."),
            {"type": "ping"}, {"type": "content_block_stop", "index": 0},
            {"type": "message_delta", "delta": {"stop_reason": "end_turn"}}, {"type": "message_stop"},
        )
        chunks = await collect(FakeResponse(lines))
        self.assertEqual("".join(chunks), "Hello there.")
        sent = collect.client.sent
        self.assertEqual(sent["headers"]["x-api-key"], "sk-test")
        self.assertEqual(sent["headers"]["anthropic-version"], "2023-06-01")
        self.assertTrue(sent["json"]["stream"])
        self.assertEqual(sent["json"]["model"], "claude-test")
        self.assertNotIn("temperature", sent["json"])  # Haiku 5.5 rejects custom values
        self.assertNotIn("tools", sent["json"])

    async def test_web_search_collects_sources_and_separates_blocks(self):
        lines = sse(
            text_start(0), text_delta("Let me check.", 0),
            {"type": "content_block_start", "index": 1, "content_block": {"type": "server_tool_use", "name": "web_search"}},
            {"type": "content_block_start", "index": 2, "content_block": {"type": "web_search_tool_result", "content": [
                {"type": "web_search_result", "url": "https://example.com/a", "title": "Example A"},
                {"type": "web_search_result", "url": "http://insecure.example/b", "title": "Skip me"},
            ]}},
            text_start(3), text_delta("It is sunny.", 3),
            {"type": "content_block_delta", "index": 3, "delta": {"type": "citations_delta", "citation": {
                "type": "web_search_result_location", "url": "https://example.org/c", "title": "Example C"}}},
            {"type": "message_stop"},
        )
        found = {}
        chunks = await collect(FakeResponse(lines), found=found)
        self.assertEqual("".join(chunks), "Let me check. It is sunny.")
        self.assertTrue(found["searched"])
        self.assertEqual(found["sources"], {"https://example.com/a": "Example A", "https://example.org/c": "Example C"})
        tools = collect.client.sent["json"]["tools"]
        self.assertEqual(tools[0]["name"], "web_search")
        self.assertEqual(tools[0]["max_uses"], 2)

    async def test_http_error_uses_api_message(self):
        body = json.dumps({"error": {"type": "invalid_request_error", "message": "Your credit balance is too low."}}).encode()
        with self.assertRaises(ClaudeAPIError) as caught:
            await collect(FakeResponse([], 400, body))
        self.assertIn("credit balance", str(caught.exception))

    async def test_bad_key_message(self):
        with self.assertRaises(ClaudeAPIError) as caught:
            await collect(FakeResponse([], 401, b"{}"))
        self.assertIn("ANTHROPIC_API_KEY", str(caught.exception))

    async def test_error_event_inside_stream(self):
        lines = sse(text_start(), {"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}})
        with self.assertRaises(ClaudeAPIError) as caught:
            await collect(FakeResponse(lines))
        self.assertIn("overloaded", str(caught.exception).lower())

    async def test_no_text_is_an_error(self):
        with self.assertRaises(ClaudeAPIError):
            await collect(FakeResponse(sse({"type": "message_stop"})))

    async def test_refusal_is_reported(self):
        lines = sse({"type": "message_delta", "delta": {"stop_reason": "refusal"}}, {"type": "message_stop"})
        with self.assertRaises(ClaudeAPIError) as caught:
            await collect(FakeResponse(lines))
        self.assertIn("declined", str(caught.exception))

    async def test_missing_key(self):
        empty = SimpleNamespace(**{**FAKE_SETTINGS.__dict__, "anthropic_api_key": ""})
        with patch.object(online_ai, "settings", empty):
            with self.assertRaises(online_ai.ClaudeConfigurationError):
                async for _ in online_ai.generate_online_response_stream("hi"):
                    pass

    async def test_last_frame_without_blank_line_is_read(self):
        lines = ["data: " + json.dumps(text_delta("done"))]
        self.assertEqual("".join(await collect(FakeResponse(lines))), "done")


if __name__ == "__main__":
    unittest.main()
