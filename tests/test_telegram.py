import json

import httpx
import pytest

from coletor.telegram import TelegramError, TelegramNotifier, discover_chat_id


def test_send_posts_html_message():
    seen = {}

    def handler(req):
        seen["url"], seen["body"] = str(req.url), json.loads(req.content)
        return httpx.Response(200, json={"ok": True})

    TelegramNotifier("T0K", 42, httpx.MockTransport(handler)).send("<b>oi</b>")
    assert seen["url"].endswith("/botT0K/sendMessage")
    assert seen["body"] == {"chat_id": 42, "text": "<b>oi</b>", "parse_mode": "HTML",
                            "disable_web_page_preview": False}


def test_send_failure_raises():
    t = httpx.MockTransport(lambda r: httpx.Response(400, json={"ok": False, "description": "chat not found"}))
    with pytest.raises(TelegramError):
        TelegramNotifier("T", 1, t).send("x")


def test_discover_chat_id_takes_latest_private_chat():
    updates = {"ok": True, "result": [
        {"message": {"chat": {"id": 111, "type": "private"}}},
        {"message": {"chat": {"id": -5, "type": "group"}}},
        {"message": {"chat": {"id": 222, "type": "private"}}},
        {"edited_message": {}},
    ]}
    t = httpx.MockTransport(lambda r: httpx.Response(200, json=updates))
    assert discover_chat_id("T", t) == 222


def test_discover_chat_id_none_when_nobody_wrote():
    t = httpx.MockTransport(lambda r: httpx.Response(200, json={"ok": True, "result": []}))
    assert discover_chat_id("T", t) is None
