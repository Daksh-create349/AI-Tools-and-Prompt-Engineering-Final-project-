"""CityCare Telegram bot with guided EN/HI reporting, voice transcription, and ticket tracking."""

import asyncio
import hashlib
import logging
import os
import re
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx2
from dotenv import dotenv_values

from .database import audit, current_draft, get_case, now, public_reply, resolve_public_receipt
from .model_client import ROOT
from .security import RateLimiter, check_untrusted_text, detect_prompt_injection, mask_pii
from .triage import CONTACT, Conflict, GateError, Missing, input_gate

LOGGER = logging.getLogger(__name__)

TELEGRAM_API = "https://api.telegram.org"
MAX_VOICE_BYTES = 10 * 1024 * 1024
MAX_VOICE_SECONDS = 120
MAX_SESSIONS = 5000
TOKEN_RE = re.compile(r"^\d+:[A-Za-z0-9_-]{20,}$")
USERNAME_RE = re.compile(r"^[A-Za-z0-9_]{5,64}$")
CASE_ID_RE = re.compile(r"^CCG-[0-9]{4}$")
SAFE_FILE_PATH_RE = re.compile(r"^[A-Za-z0-9_./-]{1,256}$")
AUDIO_SIGNATURES = (b"OggS", b"ID3", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2", b"RIFF", b"fLaC", b"\x1a\x45\xdf\xa3")


def _escape_md(text: str) -> str:
    """Escape Telegram Markdown v1 metacharacters in untrusted or dynamic text."""
    for ch in ("\\", "_", "*", "`", "["):
        text = text.replace(ch, "\\" + ch)
    return text


def _is_valid_audio(data: bytes) -> bool:
    if len(data) < 12:
        return False
    return data.startswith(AUDIO_SIGNATURES) or data[4:8] == b"ftyp"


class VoiceTranscriptionError(RuntimeError):
    """Safe machine-readable voice transcription failure."""


@dataclass(frozen=True)
class TelegramConfig:
    token: str
    username: str | None
    webhook_secret: str | None
    polling: bool


@dataclass
class ChatSession:
    ui_lang: str = "en"
    step: str = "idle"
    complaint_lang: str = "english"
    zone: str = ""
    pending_text: str = ""
    track_case_id: str = ""
    recent_tickets: list[tuple[str, str]] = field(default_factory=list)


BOT_TEXT = {
    "en": {
        "welcome": (
            "Welcome to *CityCare Indore* (Academic Prototype).\n\n"
            "You can register a synthetic sanitation grievance by *text or voice note*, "
            "or track an existing ticket."
        ),
        "btn_report": "Report an issue",
        "btn_track": "Track a ticket",
        "btn_lang": "हिंदी में बदलें",
        "btn_cancel": "Cancel",
        "choose_lang": "Step 1/3 — Select the language of your complaint:",
        "choose_zone": "Step 2/3 — Select a synthetic Indore pilot zone (optional):",
        "zone_auto": "Skip (auto-detect from text)",
        "send_complaint": (
            "Step 3/3 — Type your sanitation complaint *or send a voice note*.\n\n"
            "_Synthetic complaints only. Do not include real names, phone numbers, emails, or home addresses._"
        ),
        "transcribing": "Listening and transcribing your voice note...",
        "voice_confirm": "Transcribed text:\n\n\"{text}\"\n\nSubmit this as your complaint?",
        "btn_confirm": "Confirm & Submit",
        "btn_rerecord": "Send again",
        "registered": (
            "*Grievance Registered*\n"
            "Ticket ID: `{case_id}`\n"
            "Tracking Key: `{tracking_key}`\n"
            "Status: `queued`\n\n"
            "Save both details. You can track progress here or on the website."
        ),
        "btn_track_this": "Track {case_id}",
        "ask_case_id": "Enter your Ticket ID (example: `CCG-4000`):",
        "ask_tracking_key": "Enter your Private Tracking Key for `{case_id}`:",
        "invalid_case_id": "Please enter a valid Ticket ID like `CCG-4000`.",
        "track_not_found": "Ticket not found or tracking key is incorrect.",
        "track_status": (
            "*Ticket {case_id}*\n"
            "Status: `{status}`\n"
            "Language: `{language}`\n"
            "Updated: `{updated_at}`\n\n"
            "{reply_block}"
        ),
        "reply_approved": "*Officer-approved reply:*\n{message}{disclosure}",
        "reply_pending": "_No officer-approved reply is available yet._",
        "cancelled": "Cancelled. Use /start anytime to begin again.",
        "rate_limited": "Too many requests. Please wait a minute and try again.",
        "voice_too_large": "Voice note is too long or large (max 2 minutes / 10 MB). Please send a shorter note or type it.",
        "voice_failed": "Could not transcribe the voice note right now. Please try typing your complaint instead.",
        "pii_rejected": "Please remove phone numbers, emails, or links and use invented details only.",
        "unsafe_rejected": "Input contained unsupported characters or markup. Please send plain text only.",
        "empty_rejected": "Please send a non-empty complaint.",
        "intake_full": "This prototype has reached its synthetic ticket capacity.",
    },
    "hi": {
        "welcome": (
            "*CityCare इंदौर* (शैक्षणिक प्रोटोटाइप) में आपका स्वागत है।\n\n"
            "आप *टेक्स्ट या वॉइस नोट* से नमूना स्वच्छता शिकायत दर्ज कर सकते हैं, "
            "या अपना टिकट ट्रैक कर सकते हैं।"
        ),
        "btn_report": "शिकायत दर्ज करें",
        "btn_track": "टिकट ट्रैक करें",
        "btn_lang": "Switch to English",
        "btn_cancel": "रद्द करें",
        "choose_lang": "चरण 1/3 — अपनी शिकायत की भाषा चुनें:",
        "choose_zone": "चरण 2/3 — काल्पनिक इंदौर पायलट क्षेत्र चुनें (वैकल्पिक):",
        "zone_auto": "छोड़ें (विवरण से स्वतः पहचानें)",
        "send_complaint": (
            "चरण 3/3 — अपनी स्वच्छता समस्या लिखें *या वॉइस नोट भेजें*।\n\n"
            "_केवल काल्पनिक शिकायतें। वास्तविक नाम, फ़ोन नंबर, ईमेल या घर का पता न डालें।_"
        ),
        "transcribing": "आपका वॉइस नोट सुना और लिखा जा रहा है...",
        "voice_confirm": "लिखा गया विवरण:\n\n\"{text}\"\n\nक्या इसे शिकायत के रूप में दर्ज करें?",
        "btn_confirm": "पुष्टि करें और दर्ज करें",
        "btn_rerecord": "दोबारा भेजें",
        "registered": (
            "*शिकायत दर्ज हो गई*\n"
            "टिकट ID: `{case_id}`\n"
            "ट्रैकिंग कुंजी: `{tracking_key}`\n"
            "स्थिति: `queued`\n\n"
            "दोनों विवरण सहेजें। आप यहीं या वेबसाइट पर प्रगति देख सकते हैं।"
        ),
        "btn_track_this": "{case_id} ट्रैक करें",
        "ask_case_id": "अपना टिकट ID दर्ज करें (उदाहरण: `CCG-4000`):",
        "ask_tracking_key": "`{case_id}` के लिए अपनी निजी ट्रैकिंग कुंजी दर्ज करें:",
        "invalid_case_id": "कृपया `CCG-4000` जैसा मान्य टिकट ID लिखें।",
        "track_not_found": "टिकट नहीं मिला या ट्रैकिंग कुंजी गलत है।",
        "track_status": (
            "*टिकट {case_id}*\n"
            "स्थिति: `{status}`\n"
            "भाषा: `{language}`\n"
            "अद्यतित: `{updated_at}`\n\n"
            "{reply_block}"
        ),
        "reply_approved": "*अधिकारी-स्वीकृत उत्तर:*\n{message}{disclosure}",
        "reply_pending": "_अभी अधिकारी-स्वीकृत उत्तर उपलब्ध नहीं है।_",
        "cancelled": "रद्द किया गया। फिर से शुरू करने के लिए /start लिखें।",
        "rate_limited": "बहुत अधिक अनुरोध। कृपया एक मिनट प्रतीक्षा करें।",
        "voice_too_large": "वॉइस नोट बहुत लंबा या बड़ा है (अधिकतम 2 मिनट / 10 MB)। कृपया छोटा भेजें या टाइप करें।",
        "voice_failed": "अभी वॉइस नोट को टेक्स्ट में नहीं बदला जा सका। कृपया शिकायत टाइप करके भेजें।",
        "pii_rejected": "कृपया फ़ोन नंबर, ईमेल या लिंक हटाएँ और केवल काल्पनिक विवरण लिखें।",
        "unsafe_rejected": "अमान्य अक्षर या मार्कअप पाया गया। कृपया केवल सामान्य टेक्स्ट भेजें।",
        "empty_rejected": "कृपया खाली संदेश न भेजें।",
        "intake_full": "यह प्रोटोटाइप अपनी सिंथेटिक टिकट सीमा तक पहुँच गया है।",
    },
}


def _env_settings() -> dict[str, str]:
    return {**dotenv_values(ROOT / ".env", interpolate=False), **os.environ}


def telegram_configuration() -> TelegramConfig | None:
    settings = _env_settings()
    token = (settings.get("TELEGRAM_BOT_TOKEN") or "").strip()
    if not token:
        return None
    if not TOKEN_RE.fullmatch(token):
        raise RuntimeError("Invalid TELEGRAM_BOT_TOKEN format")
    raw_user = (settings.get("CITYCARE_TELEGRAM_BOT_USERNAME") or "").strip().lstrip("@")
    if raw_user and not USERNAME_RE.fullmatch(raw_user):
        raise RuntimeError("Invalid CITYCARE_TELEGRAM_BOT_USERNAME format")
    secret = (settings.get("CITYCARE_TELEGRAM_WEBHOOK_SECRET") or "").strip() or None
    polling = (settings.get("CITYCARE_TELEGRAM_POLLING") or "true").strip().lower() != "false"
    return TelegramConfig(token=token, username=raw_user or None, webhook_secret=secret, polling=polling)


def _audio_filename(mime_type: str) -> tuple[str, str]:
    clean = (mime_type or "audio/ogg").split(";", 1)[0].strip().lower()
    ext_map = {
        "audio/ogg": "ogg",
        "audio/opus": "ogg",
        "audio/mpeg": "mp3",
        "audio/mp3": "mp3",
        "audio/mp4": "m4a",
        "audio/m4a": "m4a",
        "audio/wav": "wav",
        "audio/x-wav": "wav",
        "audio/webm": "webm",
        "audio/flac": "flac",
    }
    ext = ext_map.get(clean, "ogg")
    return f"voice.{ext}", clean


async def transcribe_voice(
    audio_bytes: bytes,
    *,
    filename: str = "voice.ogg",
    mime_type: str = "audio/ogg",
    language_hint: str = "english",
    http: httpx2.AsyncClient | None = None,
) -> str:
    """Transcribe voice audio strictly using OpenAI Whisper (no Gemini or Groq)."""
    if not audio_bytes or len(audio_bytes) > MAX_VOICE_BYTES:
        raise VoiceTranscriptionError("voice_too_large")
    settings = _env_settings()
    openai_key = (settings.get("OPENAI_API_KEY") or "").strip()
    if not openai_key:
        raise VoiceTranscriptionError("openai_key_missing")
    resolved_name, resolved_mime = _audio_filename(mime_type)
    if filename and "." in filename:
        resolved_name = filename
    data = {"model": "whisper-1", "response_format": "json"}
    if language_hint == "hindi":
        data["language"] = "hi"
    if http is not None:
        return await _post_openai_transcription(http, openai_key, data, resolved_name, audio_bytes, resolved_mime)
    async with httpx2.AsyncClient(timeout=httpx2.Timeout(30, connect=10), follow_redirects=False, trust_env=False) as client:
        return await _post_openai_transcription(client, openai_key, data, resolved_name, audio_bytes, resolved_mime)


async def _post_openai_transcription(
    client: httpx2.AsyncClient,
    openai_key: str,
    data: dict,
    resolved_name: str,
    audio_bytes: bytes,
    resolved_mime: str,
) -> str:
    try:
        resp = await client.post(
            "https://api.openai.com/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {openai_key}"},
            data=data,
            files={"file": (resolved_name, audio_bytes, resolved_mime)},
        )
        if resp.status_code == 200:
            text = (resp.json().get("text") or "").strip()
            if text:
                return text
            raise VoiceTranscriptionError("empty_transcript")
        LOGGER.warning("OpenAI voice transcription failed http=%s", resp.status_code)
        raise VoiceTranscriptionError(f"openai_http_{resp.status_code}")
    except VoiceTranscriptionError:
        raise
    except Exception as exc:
        LOGGER.warning("OpenAI voice transcription error type=%s", type(exc).__name__)
        raise VoiceTranscriptionError("voice_transcription_unavailable") from None


class TelegramBot:
    """Async Telegram bot integrated with CityCare Store and Workflow."""

    def __init__(self, config: TelegramConfig, store, workflow):
        self.config = config
        self.store = store
        self.workflow = workflow
        self.sessions: dict[int, ChatSession] = {}
        self.limiter = RateLimiter(enabled=True)
        self._background_tasks: set[asyncio.Task] = set()
        self._http = httpx2.AsyncClient(
            timeout=httpx2.Timeout(40, connect=10), follow_redirects=False, trust_env=False,
        )

    async def close(self):
        for task in list(self._background_tasks):
            task.cancel()
        await self._http.aclose()

    def _session(self, chat_id: int) -> ChatSession:
        if chat_id not in self.sessions:
            if len(self.sessions) >= MAX_SESSIONS:
                oldest = next(iter(self.sessions))
                self.sessions.pop(oldest, None)
            self.sessions[chat_id] = ChatSession()
        return self.sessions[chat_id]

    def _audit_security(self, case_id: str, event: str, data: dict):
        try:
            with self.store.session(write=True) as db:
                audit(db, case_id, event, data, "telegram-bot")
        except Exception:
            pass

    def _t(self, sess: ChatSession, key: str, **kwargs) -> str:
        template = BOT_TEXT[sess.ui_lang][key]
        return template.format(**kwargs) if kwargs else template

    async def _api(self, method: str, payload: dict):
        url = f"{TELEGRAM_API}/bot{self.config.token}/{method}"
        resp = await self._http.post(url, json=payload)
        if resp.status_code != 200:
            LOGGER.warning("Telegram API %s returned http=%s", method, resp.status_code)
            return None
        return resp.json()

    async def _send(self, chat_id: int, text: str, *, buttons: list[list[dict]] | None = None):
        payload: dict = {"chat_id": chat_id, "text": text, "parse_mode": "Markdown"}
        if buttons:
            payload["reply_markup"] = {"inline_keyboard": buttons}
        await self._api("sendMessage", payload)

    async def _answer_callback(self, callback_id: str):
        await self._api("answerCallbackQuery", {"callback_query_id": callback_id})

    async def _download_file(self, file_id: str) -> bytes:
        info = await self._api("getFile", {"file_id": file_id})
        file_path = ((info or {}).get("result") or {}).get("file_path")
        if (not isinstance(file_path, str) or not SAFE_FILE_PATH_RE.fullmatch(file_path)
                or file_path.startswith("/") or ".." in file_path):
            raise VoiceTranscriptionError("telegram_file_unavailable")
        url = f"{TELEGRAM_API}/file/bot{self.config.token}/{file_path}"
        resp = await self._http.get(url)
        if resp.status_code != 200 or len(resp.content) > MAX_VOICE_BYTES:
            raise VoiceTranscriptionError("voice_too_large")
        if not _is_valid_audio(resp.content):
            raise VoiceTranscriptionError("invalid_audio_format")
        return resp.content

    def _home_buttons(self, sess: ChatSession) -> list[list[dict]]:
        return [
            [{"text": self._t(sess, "btn_report"), "callback_data": "menu:report"}],
            [{"text": self._t(sess, "btn_track"), "callback_data": "menu:track"}],
            [{"text": self._t(sess, "btn_lang"), "callback_data": "menu:toggle_lang"}],
        ]

    async def _send_welcome(self, chat_id: int, sess: ChatSession):
        sess.step = "idle"
        await self._send(chat_id, self._t(sess, "welcome"), buttons=self._home_buttons(sess))

    async def _prompt_language(self, chat_id: int, sess: ChatSession):
        sess.step = "await_lang"
        await self._send(
            chat_id,
            self._t(sess, "choose_lang"),
            buttons=[
                [
                    {"text": "English", "callback_data": "lang:english"},
                    {"text": "हिंदी", "callback_data": "lang:hindi"},
                    {"text": "Hinglish", "callback_data": "lang:hinglish"},
                ],
                [{"text": self._t(sess, "btn_cancel"), "callback_data": "menu:cancel"}],
            ],
        )

    async def _prompt_zone(self, chat_id: int, sess: ChatSession):
        sess.step = "await_zone"
        await self._send(
            chat_id,
            self._t(sess, "choose_zone"),
            buttons=[
                [
                    {"text": "CW-01 · Sector 1", "callback_data": "zone:CW-01"},
                    {"text": "CW-02 · Sector 2", "callback_data": "zone:CW-02"},
                ],
                [
                    {"text": "CW-03 · Sector 3", "callback_data": "zone:CW-03"},
                    {"text": "CW-04 · Sector 4", "callback_data": "zone:CW-04"},
                ],
                [{"text": self._t(sess, "zone_auto"), "callback_data": "zone:none"}],
                [{"text": self._t(sess, "btn_cancel"), "callback_data": "menu:cancel"}],
            ],
        )

    async def _register_complaint(self, chat_id: int, sess: ChatSession, raw_text: str):
        if self.limiter.check("tg_submit", str(chat_id), limit=10, window_s=60) is not None:
            self._audit_security("SECURITY", "rate_limited", {"bucket": "tg_submit", "chat_id_hash": hashlib.sha256(str(chat_id).encode()).hexdigest()[:12]})
            await self._send(chat_id, self._t(sess, "rate_limited"))
            return
        base = raw_text.strip()
        tag = f"\nPilot ward: {sess.zone}" if sess.zone and sess.zone not in base else ""
        max_base = 8000 - len(tag)
        complaint_text = (base[:max_base].rstrip() if len(base) > max_base else base) + tag
        try:
            input_gate({"case_id": "CCG-4000", "complaint_text": complaint_text})
        except GateError as err:
            code = str(err)
            with self.store.session(write=True) as db:
                audit(db, "SECURITY", "unsafe_input_blocked",
                      {"channel": "telegram_bot", "code": code, "preview": mask_pii(complaint_text[:100])})
            key = "pii_rejected" if code == "possible_personal_data" else "empty_rejected" if code == "empty_input" else "unsafe_rejected"
            await self._send(chat_id, self._t(sess, key))
            return

        cues = detect_prompt_injection(complaint_text)
        tracking_key = secrets.token_urlsafe(24)
        started = time.monotonic()
        with self.store.session(write=True) as db:
            used = {row[0] for row in db.execute(
                "SELECT case_id FROM grievances WHERE case_id BETWEEN 'CCG-4000' AND 'CCG-8999'")}
            case_id = next((case for n in range(4000, 9000) if (case := f"CCG-{n}") not in used), None)
            if case_id is None:
                await self._send(chat_id, self._t(sess, "intake_full"))
                return
            stamp = now()
            db.execute(
                """INSERT INTO grievances(case_id,complaint_text,language,model,created_at,updated_at)
                   VALUES (?,?,?,'fast',?,?)""",
                (case_id, complaint_text, sess.complaint_lang, stamp, stamp),
            )
            db.execute("INSERT INTO public_receipts VALUES (?,?)",
                       (case_id, hashlib.sha256(tracking_key.encode()).hexdigest()))
            self.store._stage(db, case_id, "input_validation", "passed", "ok", round((time.monotonic() - started) * 1000), {})
            audit(db, case_id, "registered", {"synthetic": True, "channel": "telegram_bot"})
            if cues:
                audit(db, case_id, "prompt_injection_suspected", {"patterns": cues, "channel": "telegram_bot"})

        sess.recent_tickets = ([(case_id, tracking_key)] + sess.recent_tickets)[:5]
        sess.step = "idle"
        sess.pending_text = ""

        # Process AI triage asynchronously so user gets receipt immediately.
        task = asyncio.create_task(self._process_safe(case_id, chat_id, sess))
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)

        await self._send(
            chat_id,
            self._t(sess, "registered", case_id=case_id, tracking_key=tracking_key),
            buttons=[
                [{"text": self._t(sess, "btn_track_this", case_id=case_id), "callback_data": f"quicktrack:{case_id}"}],
                [{"text": self._t(sess, "btn_report"), "callback_data": "menu:report"}],
            ],
        )

    async def _process_safe(self, case_id: str, chat_id: int | None = None, sess: ChatSession | None = None):
        try:
            await self.workflow.process(case_id, "telegram-bot")
            if chat_id is not None and sess is not None:
                row = self.store.ticket(case_id)
                if row["status"] == "awaiting_review":
                    msg = (
                        f"✅ `{case_id}` processed.\n"
                        f"Status: `awaiting_review`\n"
                        f"Queue: `{row['current_queue'] or 'Triage'}`"
                        if sess.ui_lang == "en"
                        else f"✅ `{case_id}` संसाधित हो गया।\nस्थिति: `awaiting_review`\nकतार: `{row['current_queue'] or 'Triage'}`"
                    )
                    await self._send(chat_id, msg)
                elif row["status"] == "manual_review":
                    LOGGER.warning("Telegram triage held case=%s code=%s", case_id, row["failure_code"])
        except (Conflict, Exception) as exc:
            LOGGER.warning("Background telegram triage stopped case=%s type=%s", case_id, type(exc).__name__)

    async def _lookup_ticket(self, chat_id: int, sess: ChatSession, case_id: str, tracking_key: str):
        if self.limiter.check("tg_track", str(chat_id), limit=20, window_s=60) is not None:
            self._audit_security(case_id, "rate_limited", {"bucket": "tg_track", "chat_id_hash": hashlib.sha256(str(chat_id).encode()).hexdigest()[:12]})
            await self._send(chat_id, self._t(sess, "rate_limited"))
            return
        with self.store.session() as db:
            resolved_id = resolve_public_receipt(db, case_id, tracking_key)
            if resolved_id is None:
                audit(db, case_id, "public_track_failed", {"channel": "telegram_bot"})
                await self._send(chat_id, self._t(sess, "track_not_found"))
                return
            row = get_case(db, resolved_id)
            reply_block = self._t(sess, "reply_pending")
            if row["status"] == "approved":
                draft = current_draft(db, row)
                if draft and draft["route_revision"] == row["route_revision"]:
                    reply = public_reply(draft)
                    disclosure = reply.get("transparency_line")
                    reply_block = self._t(
                        sess, "reply_approved",
                        message=_escape_md(reply["message"]),
                        disclosure=f"\n_{_escape_md(disclosure)}_" if disclosure else "",
                    )
            await self._send(
                chat_id,
                self._t(
                    sess, "track_status",
                    case_id=row["case_id"], status=row["status"],
                    language=row["language"], updated_at=row["updated_at"], reply_block=reply_block,
                ),
                buttons=self._home_buttons(sess),
            )
        sess.step = "idle"

    async def handle_update(self, update: dict):
        if callback := update.get("callback_query"):
            await self._handle_callback(callback)
            return
        message = update.get("message")
        if not message or "chat" not in message:
            return
        chat_id = message["chat"]["id"]
        sess = self._session(chat_id)
        text = (message.get("text") or "").strip()

        if text.startswith("/start") or text.startswith("/help"):
            await self._send_welcome(chat_id, sess)
            return
        if text.startswith("/cancel"):
            sess.step = "idle"
            sess.pending_text = ""
            await self._send(chat_id, self._t(sess, "cancelled"), buttons=self._home_buttons(sess))
            return
        if text.startswith("/report"):
            await self._prompt_language(chat_id, sess)
            return
        if text.startswith("/track"):
            sess.step = "await_track_id"
            await self._send(chat_id, self._t(sess, "ask_case_id"))
            return
        if text.startswith("/lang"):
            sess.ui_lang = "hi" if sess.ui_lang == "en" else "en"
            await self._send_welcome(chat_id, sess)
            return

        if sess.step == "await_track_id":
            candidate = text.upper()
            if not CASE_ID_RE.fullmatch(candidate):
                await self._send(chat_id, self._t(sess, "invalid_case_id"))
                return
            sess.track_case_id = candidate
            sess.step = "await_track_key"
            await self._send(chat_id, self._t(sess, "ask_tracking_key", case_id=candidate))
            return

        if sess.step == "await_track_key":
            await self._lookup_ticket(chat_id, sess, sess.track_case_id, text)
            return

        # Voice / Audio message
        voice = message.get("voice") or message.get("audio")
        if voice:
            if self.limiter.check("tg_voice", str(chat_id), limit=5, window_s=60) is not None:
                self._audit_security("SECURITY", "rate_limited", {"bucket": "tg_voice", "chat_id_hash": hashlib.sha256(str(chat_id).encode()).hexdigest()[:12]})
                await self._send(chat_id, self._t(sess, "rate_limited"))
                return
            if sess.step == "idle":
                sess.complaint_lang = "hindi" if sess.ui_lang == "hi" else "english"
                sess.zone = ""
            if voice.get("duration", 0) > MAX_VOICE_SECONDS or voice.get("file_size", 0) > MAX_VOICE_BYTES:
                await self._send(chat_id, self._t(sess, "voice_too_large"))
                return
            await self._send(chat_id, self._t(sess, "transcribing"))
            try:
                audio = await self._download_file(voice["file_id"])
                mime = voice.get("mime_type") or "audio/ogg"
                transcript = await transcribe_voice(
                    audio, mime_type=mime, language_hint=sess.complaint_lang,
                )
            except VoiceTranscriptionError as err:
                code = str(err)
                self._audit_security("SECURITY", "telegram_voice_rejected", {"code": code})
                key = "voice_too_large" if code == "voice_too_large" else "voice_failed"
                await self._send(chat_id, self._t(sess, key))
                return
            if issue := check_untrusted_text(transcript):
                self._audit_security("SECURITY", "unsafe_input_blocked", {"channel": "telegram_voice", "code": issue})
                key = "empty_rejected" if issue == "empty_input" else "unsafe_rejected"
                await self._send(chat_id, self._t(sess, key))
                return
            if CONTACT.search(transcript):
                self._audit_security("SECURITY", "unsafe_input_blocked",
                                     {"channel": "telegram_voice", "code": "possible_personal_data", "preview": mask_pii(transcript[:100])})
                await self._send(chat_id, self._t(sess, "pii_rejected"))
                return
            sess.pending_text = transcript
            sess.step = "confirm_voice"
            await self._send(
                chat_id,
                self._t(sess, "voice_confirm", text=_escape_md(transcript)),
                buttons=[
                    [{"text": self._t(sess, "btn_confirm"), "callback_data": "voice:confirm"}],
                    [{"text": self._t(sess, "btn_rerecord"), "callback_data": "voice:rerecord"}],
                    [{"text": self._t(sess, "btn_cancel"), "callback_data": "menu:cancel"}],
                ],
            )
            return

        if sess.step == "await_complaint" and text:
            await self._register_complaint(chat_id, sess, text)
            return

        if text:
            await self._send_welcome(chat_id, sess)

    async def _handle_callback(self, callback: dict):
        await self._answer_callback(callback["id"])
        message = callback.get("message") or {}
        chat_id = (message.get("chat") or {}).get("id")
        if chat_id is None:
            return
        sess = self._session(chat_id)
        data = callback.get("data") or ""

        if data == "menu:toggle_lang":
            sess.ui_lang = "hi" if sess.ui_lang == "en" else "en"
            await self._send_welcome(chat_id, sess)
        elif data == "menu:report":
            await self._prompt_language(chat_id, sess)
        elif data == "menu:track":
            sess.step = "await_track_id"
            buttons = [[{"text": self._t(sess, "btn_track_this", case_id=cid), "callback_data": f"quicktrack:{cid}"}]
                       for cid, _ in sess.recent_tickets]
            buttons.append([{"text": self._t(sess, "btn_cancel"), "callback_data": "menu:cancel"}])
            await self._send(chat_id, self._t(sess, "ask_case_id"), buttons=buttons)
        elif data == "menu:cancel":
            sess.step = "idle"
            sess.pending_text = ""
            await self._send(chat_id, self._t(sess, "cancelled"), buttons=self._home_buttons(sess))
        elif data.startswith("lang:"):
            choice = data.split(":", 1)[1]
            if choice in {"english", "hindi", "hinglish"}:
                sess.complaint_lang = choice
                await self._prompt_zone(chat_id, sess)
        elif data.startswith("zone:"):
            choice = data.split(":", 1)[1]
            sess.zone = "" if choice == "none" else choice
            sess.step = "await_complaint"
            await self._send(chat_id, self._t(sess, "send_complaint"))
        elif data == "voice:confirm" and sess.pending_text:
            await self._register_complaint(chat_id, sess, sess.pending_text)
        elif data == "voice:rerecord":
            sess.pending_text = ""
            sess.step = "await_complaint"
            await self._send(chat_id, self._t(sess, "send_complaint"))
        elif data.startswith("quicktrack:"):
            cid = data.split(":", 1)[1]
            match = next((key for ticket_id, key in sess.recent_tickets if ticket_id == cid), None)
            if match:
                await self._lookup_ticket(chat_id, sess, cid, match)
            else:
                sess.track_case_id = cid
                sess.step = "await_track_key"
                await self._send(chat_id, self._t(sess, "ask_tracking_key", case_id=cid))

    async def poll_forever(self):
        offset = 0
        # Ensure webhook is cleared before long polling
        try:
            await self._api("deleteWebhook", {"drop_pending_updates": False})
        except Exception:
            pass
        while True:
            try:
                url = f"{TELEGRAM_API}/bot{self.config.token}/getUpdates"
                resp = await self._http.post(url, json={"offset": offset, "timeout": 25})
                if resp.status_code == 200:
                    for update in resp.json().get("result") or []:
                        offset = max(offset, update["update_id"] + 1)
                        await self.handle_update(update)
                else:
                    await asyncio.sleep(5)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                LOGGER.warning("Telegram polling error type=%s", type(exc).__name__)
                await asyncio.sleep(5)
