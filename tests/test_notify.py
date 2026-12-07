import pytest

from tracker.notify import send_message, send_telegram


def test_telegram_request():
    calls = []

    def post(url, data):
        calls.append((url, data))
        return {"ok": True}

    send_telegram("✈️ Flight deal", "body text", {"TELEGRAM_BOT_TOKEN": "123:abc",
                                                  "TELEGRAM_CHAT_ID": "42"}, post)
    (url, data), = calls
    assert url == "https://api.telegram.org/bot123:abc/sendMessage"
    assert data["chat_id"] == "42"
    assert data["text"] == "✈️ Flight deal\n\nbody text"
    assert data["disable_web_page_preview"] == "true"


def test_telegram_splits_long_messages():
    calls = []
    body = "\n".join(f"line {i} " + "x" * 80 for i in range(200))  # ~18k chars
    send_telegram("S", body, {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "1"},
                  lambda u, d: calls.append(d) or {"ok": True})
    assert len(calls) >= 5
    assert all(len(d["text"]) <= 4096 for d in calls)
    assert "".join(d["text"] for d in calls).count("line ") == 200


def test_telegram_error_raises_with_reason():
    with pytest.raises(RuntimeError, match="chat not found"):
        send_telegram("S", "b", {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "1"},
                      lambda u, d: {"ok": False, "description": "Bad Request: chat not found"})


def test_send_message_prefers_telegram_then_email(monkeypatch):
    used = []
    monkeypatch.setattr("tracker.notify.send_telegram", lambda s, b, e: used.append("tg"))
    monkeypatch.setattr("tracker.notify.send_email", lambda s, b, e: used.append("email"))
    send_message("S", "b", {"TELEGRAM_BOT_TOKEN": "t", "TELEGRAM_CHAT_ID": "1"})
    send_message("S", "b", {"SMTP_USER": "u", "SMTP_PASSWORD": "p"})
    assert used == ["tg", "email"]
    with pytest.raises(RuntimeError, match="TELEGRAM_BOT_TOKEN"):
        send_message("S", "b", {})
