"""Tests for CityCare Telegram bot guided flow, voice transcription, and security."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from backend.database import Store
from backend.main import create_app
from backend.telegram_bot import TelegramBot, TelegramConfig, _escape_md, _is_valid_audio
from backend.triage import RoutingRules
from backend.workflow import Workflow


class FakeWorkflow:
    async def process(self, case_id, actor):
        return None


class TelegramBotTests(unittest.IsolatedAsyncioTestCase):
    async def test_guided_text_report_and_quick_track(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "citycare.sqlite3")
            store.initialize()
            cfg = TelegramConfig(token="123456:ABCDEFGHIJKLMNOPQRSTUVWXYZ12345", username="citycare_test_bot",
                                 webhook_secret="sec-123", polling=False)
            bot = TelegramBot(cfg, store, FakeWorkflow())
            sent: list[tuple[int, str]] = []

            async def fake_send(chat_id, text, *, buttons=None):
                sent.append((chat_id, text))

            bot._send = fake_send
            bot._answer_callback = AsyncMock()

            await bot.handle_update({"message": {"chat": {"id": 101}, "text": "/start"}})
            await bot.handle_update({"callback_query": {"id": "c1", "data": "menu:report", "message": {"chat": {"id": 101}}}})
            await bot.handle_update({"callback_query": {"id": "c2", "data": "lang:hindi", "message": {"chat": {"id": 101}}}})
            await bot.handle_update({"callback_query": {"id": "c3", "data": "zone:CW-02", "message": {"chat": {"id": 101}}}})
            await bot.handle_update({"message": {"chat": {"id": 101}, "text": "पायलट वार्ड में नाली बंद है।"}})

            self.assertTrue(any("CCG-4000" in msg for _, msg in sent))
            ticket = store.ticket("CCG-4000")
            self.assertEqual(ticket["language"], "hindi")
            self.assertIn("Pilot ward: CW-02", ticket["complaint_text"])

            # Quick track
            sent.clear()
            await bot.handle_update({"callback_query": {"id": "c4", "data": "quicktrack:CCG-4000", "message": {"chat": {"id": 101}}}})
            self.assertTrue(any("CCG-4000" in msg and "queued" in msg for _, msg in sent))
            await bot.close()

    async def test_voice_transcription_and_pii_block(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "citycare.sqlite3")
            store.initialize()
            cfg = TelegramConfig(token="123456:ABCDEFGHIJKLMNOPQRSTUVWXYZ12345", username="citycare_test_bot",
                                 webhook_secret=None, polling=False)
            bot = TelegramBot(cfg, store, FakeWorkflow())
            sent: list[str] = []

            async def fake_send(_chat_id, text, *, buttons=None):
                sent.append(text)

            bot._send = fake_send
            bot._answer_callback = AsyncMock()
            bot._download_file = AsyncMock(return_value=b"fake-ogg-audio")

            with patch("backend.telegram_bot.transcribe_voice", new=AsyncMock(return_value="Overflowing drain near CW-01 market.")):
                await bot.handle_update({
                    "message": {
                        "chat": {"id": 202},
                        "voice": {"file_id": "file-1", "duration": 8, "file_size": 4096, "mime_type": "audio/ogg"},
                    }
                })
            self.assertTrue(any("Overflowing drain near CW-01 market." in m for m in sent))

            await bot.handle_update({"callback_query": {"id": "v1", "data": "voice:confirm", "message": {"chat": {"id": 202}}}})
            ticket = store.ticket("CCG-4000")
            self.assertIn("Overflowing drain near CW-01 market.", ticket["complaint_text"])

            # PII in text should be rejected
            sent.clear()
            await bot.handle_update({"callback_query": {"id": "r1", "data": "menu:report", "message": {"chat": {"id": 202}}}})
            await bot.handle_update({"callback_query": {"id": "r2", "data": "lang:english", "message": {"chat": {"id": 202}}}})
            await bot.handle_update({"callback_query": {"id": "r3", "data": "zone:none", "message": {"chat": {"id": 202}}}})
            await bot.handle_update({"message": {"chat": {"id": 202}, "text": "Call me at 9876543210 for drain issue"}})
            self.assertTrue(any("phone numbers" in m for m in sent))
            await bot.close()


class ChannelsEndpointTests(unittest.TestCase):
    def test_channels_endpoint_available(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(Path(tmp) / "citycare.sqlite3", officer_tokens={"o1": "t" * 32})
            with TestClient(app) as client:
                res = client.get("/api/channels")
                self.assertEqual(res.status_code, 200)
                self.assertIn("telegram_enabled", res.json())


class TelegramSecurityTests(unittest.IsolatedAsyncioTestCase):
    def test_audio_signature_and_markdown_escape(self):
        self.assertTrue(_is_valid_audio(b"OggS\x00\x02" + b"\x00" * 20))
        self.assertTrue(_is_valid_audio(b"RIFF\x00\x00\x00\x00WAVE"))
        self.assertFalse(_is_valid_audio(b"<script>alert(1)</script>"))
        self.assertFalse(_is_valid_audio(b"short"))
        escaped = _escape_md("[click](http://evil) *bold* _it_ `code`")
        self.assertIn("\\[click]", escaped)
        self.assertIn("\\*bold\\*", escaped)

    async def test_voice_pii_rejected_and_rate_limited(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "citycare.sqlite3")
            store.initialize()
            cfg = TelegramConfig(token="123456:ABCDEFGHIJKLMNOPQRSTUVWXYZ12345", username="citycare_test_bot",
                                 webhook_secret="sec-123", polling=False)
            bot = TelegramBot(cfg, store, FakeWorkflow())
            sent: list[str] = []

            async def fake_send(_chat_id, text, *, buttons=None):
                sent.append(text)

            bot._send = fake_send
            bot._answer_callback = AsyncMock()
            bot._download_file = AsyncMock(return_value=b"OggS" + b"\x00" * 20)

            with patch("backend.telegram_bot.transcribe_voice", new=AsyncMock(return_value="Call me at 9876543210")):
                await bot.handle_update({
                    "message": {"chat": {"id": 303}, "voice": {"file_id": "f1", "duration": 5, "file_size": 100}}
                })
            self.assertTrue(any("phone numbers" in m for m in sent))
            self.assertEqual(bot._session(303).pending_text, "")

            # Exhaust voice rate limit (limit=5 per 60s; 1 already used above -> 4 more allowed, 6th blocked)
            with patch("backend.telegram_bot.transcribe_voice", new=AsyncMock(return_value="Drain blocked at CW-01")):
                for _ in range(4):
                    await bot.handle_update({
                        "message": {"chat": {"id": 303}, "voice": {"file_id": "f2", "duration": 5, "file_size": 100}}
                    })
                sent.clear()
                await bot.handle_update({
                    "message": {"chat": {"id": 303}, "voice": {"file_id": "f3", "duration": 5, "file_size": 100}}
                })
            self.assertTrue(any("Too many requests" in m for m in sent))
            await bot.close()

    async def test_webhook_requires_secret(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = create_app(Path(tmp) / "citycare.sqlite3", officer_tokens={"o1": "t" * 32})
            with TestClient(app) as client:
                cfg = TelegramConfig(token="123456:ABCDEFGHIJKLMNOPQRSTUVWXYZ12345", username="citycare_test_bot",
                                     webhook_secret="my-secret", polling=False)
                store = Store(Path(tmp) / "citycare.sqlite3")
                bot = TelegramBot(cfg, store, FakeWorkflow())
                app.state.telegram_config = cfg
                app.state.telegram_bot = bot

                bad = client.post("/api/telegram/webhook", json={"update_id": 1},
                                  headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"})
                self.assertEqual(bad.status_code, 403)
                ok = client.post("/api/telegram/webhook", json={"update_id": 1},
                                 headers={"X-Telegram-Bot-Api-Secret-Token": "my-secret"})
                self.assertEqual(ok.status_code, 200)
                await bot.close()


if __name__ == "__main__":
    unittest.main()
