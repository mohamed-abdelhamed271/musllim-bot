#!/usr/bin/env python3
"""Musllim_bot - Telegram menu bot.

Sections: ABAT (150 quiz polls), Musllim Top One, Domino, AI Chat.
Talks to the Telegram Bot API directly (long polling) and serves a tiny
HTTP health endpoint so it can run as a Render web service.
"""

import json
import logging
import os
import re
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import requests

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("musllim-bot")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
API = f"https://api.telegram.org/bot{BOT_TOKEN}"
PORT = int(os.environ.get("PORT", "8080"))
DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE_DIR, "data", "musllim.db"))
QUESTIONS_PATH = os.path.join(BASE_DIR, "questions.json")

LINKS = {
    "topone": "https://musllim-download.onrender.com",
    "domino": "https://domino-game-transfer.onrender.com",
    "domino_backup": "https://musllim-domino.netlify.app",
    "aichat": "https://ai-open-chat.onrender.com",
}

YTDLP = os.environ.get("YTDLP_BASE", "https://musllim-ytdlp.onrender.com/")

TOPONE_STATUS = (
    "شغال على يوتيوب 1080p و TikTok و Instagram و Facebook و X "
    "و Vimeo و Dailymotion و SoundCloud."
)

with open(QUESTIONS_PATH, encoding="utf-8") as fh:
    QUESTIONS = json.load(fh)
TOTAL = len(QUESTIONS)

# poll_id -> {user_id, idx, chat_id}
PENDING = {}

MAIN_MENU = {
    "inline_keyboard": [
        [{"text": "ABAT", "callback_data": "abat"},
         {"text": "Download", "callback_data": "topone"}],
        [{"text": "Domino", "callback_data": "domino"},
         {"text": "AI Chat", "callback_data": "aichat"}],
        [{"text": "Instinct", "url": "https://t.me/instinct_telegram_bot"}],
    ]
}

QUIZ_CONTROLS = {
    "inline_keyboard": [
        [{"text": "⏹ وقف الاختبار", "callback_data": "abat:stop"}],
        [{"text": "⬅️ المنيو", "callback_data": "menu"}],
    ]
}

BACK_ROW = [{"text": "⬅️ رجوع للمنيو", "callback_data": "menu"}]


# ---------------------------------------------------------------- storage

def db():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.execute(
        """CREATE TABLE IF NOT EXISTS progress (
               user_id    INTEGER PRIMARY KEY,
               idx        INTEGER NOT NULL DEFAULT 0,
               correct    INTEGER NOT NULL DEFAULT 0,
               wrong      INTEGER NOT NULL DEFAULT 0,
               active     INTEGER NOT NULL DEFAULT 0,
               updated_at TEXT
           )"""
    )
    return conn


def get_progress(user_id):
    conn = db()
    try:
        row = conn.execute(
            "SELECT idx, correct, wrong, active FROM progress WHERE user_id = ?", (user_id,)
        ).fetchone()
    finally:
        conn.close()
    return row if row else (0, 0, 0, 0)


def set_progress(user_id, idx, correct, wrong, active):
    conn = db()
    try:
        conn.execute(
            """INSERT INTO progress (user_id, idx, correct, wrong, active, updated_at)
               VALUES (?, ?, ?, ?, ?, datetime('now'))
               ON CONFLICT(user_id) DO UPDATE SET
                   idx = excluded.idx,
                   correct = excluded.correct,
                   wrong = excluded.wrong,
                   active = excluded.active,
                   updated_at = excluded.updated_at""",
            (user_id, idx, correct, wrong, active),
        )
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------- telegram

def api(method, payload=None, timeout=30):
    """Call a Bot API method, retrying transient failures."""
    if not BOT_TOKEN:
        log.error("TELEGRAM_BOT_TOKEN is missing; cannot call %s", method)
        return None
    url = f"{API}/{method}"
    for attempt in range(3):
        try:
            r = requests.post(url, json=payload or {}, timeout=timeout)
            try:
                data = r.json()
            except ValueError:
                log.warning("%s: non-JSON response (%s)", method, r.status_code)
                time.sleep(2)
                continue
            if data.get("ok"):
                return data.get("result")
            log.warning("%s failed: %s", method, data)
            if r.status_code == 429:
                retry = int((data.get("parameters") or {}).get("retry_after", 3))
                time.sleep(min(retry, 30))
                continue
            return None
        except requests.RequestException as exc:
            log.warning("%s error (attempt %s): %s", method, attempt + 1, exc)
            time.sleep(2)
    return None


def shorten(text, limit):
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def show(chat_id, text, keyboard, message_id=None):
    """Edit an existing message when possible, otherwise send a new one."""
    if message_id:
        res = api(
            "editMessageText",
            {
                "chat_id": chat_id,
                "message_id": message_id,
                "text": text,
                "reply_markup": keyboard,
                "disable_web_page_preview": True,
            },
        )
        if res is not None:
            return res
    return api(
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": text,
            "reply_markup": keyboard,
            "disable_web_page_preview": True,
        },
    )


def send_main_menu(chat_id, message_id=None, text=None):
    if text is None:
        text = (
            "أهلاً بيك في Musllim 👋\n"
            "اختار من المنيو:"
        )
    return show(chat_id, text, MAIN_MENU, message_id)


def abat_menu(chat_id, user_id, message_id=None):
    idx, correct, wrong, active = get_progress(user_id)
    lines = ["قسم ABAT — 150 سؤال اختيار من متعدد."]
    if idx or correct or wrong:
        lines.append(f"آخر موقف: سؤال {min(idx + 1, TOTAL)} من {TOTAL} — صح {correct} ✅ / غلط {wrong} ❌")
    if idx >= TOTAL:
        lines.append("خلصت كل الأسئلة، تقدر تبدأ من الأول تاني.")
    resume_label = "⏩ كمّل من حيث وقفت" if idx < TOTAL else "⏩ كمّل (خلصت كل الأسئلة)"
    keyboard = {
        "inline_keyboard": [
            [{"text": "▶️ ابدأ من الأول", "callback_data": "abat:start"}],
            [{"text": resume_label, "callback_data": "abat:resume"}],
            [{"text": "📊 نتيجتي", "callback_data": "abat:score"}],
            BACK_ROW,
        ]
    }
    return show(chat_id, "\n".join(lines), keyboard, message_id)


def score_text(user_id):
    idx, correct, wrong, _active = get_progress(user_id)
    answered = correct + wrong
    text = (
        f"نتيجتك في ABAT:\n"
        f"✅ صح: {correct}\n"
        f"❌ غلط: {wrong}\n"
        f"اتجاوب: {answered} من {TOTAL}"
    )
    if idx < TOTAL:
        text += f"\nواقف عند سؤال {idx + 1}."
    return text


def send_question(chat_id, user_id):
    idx, correct, wrong, _active = get_progress(user_id)
    if idx >= TOTAL:
        return finish(chat_id, user_id)
    q = QUESTIONS[idx]
    options = [shorten(o, 100) for o in q["options"]]
    poll = api(
        "sendPoll",
        {
            "chat_id": chat_id,
            "question": shorten(q["q"], 300),
            "options": options,
            "type": "quiz",
            "correct_option_id": int(q["correct"]),
            "explanation": shorten(q.get("exp", ""), 200),
            "is_anonymous": False,
            "allows_multiple_answers": False,
        },
    )
    if not poll:
        api(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": "حصلت مشكلة في إرسال السؤال. اضغط «كمّل من حيث وقفت» وجرّب تاني.",
                "reply_markup": QUIZ_CONTROLS,
            },
        )
        return None
    # Keep the pending map small: drop stale entries for this user.
    for pid in [k for k, v in PENDING.items() if v["user_id"] == user_id]:
        PENDING.pop(pid, None)
    PENDING[poll["poll_id"]] = {"user_id": user_id, "idx": idx, "chat_id": chat_id}
    return poll


def finish(chat_id, user_id):
    set_progress(user_id, TOTAL, *get_progress(user_id)[1:3], 0)
    idx, correct, wrong, _ = get_progress(user_id)
    text = (
        "خلصت الـ150 سؤال 🎉\n"
        f"✅ صح: {correct}\n"
        f"❌ غلط: {wrong}\n"
        f"النسبة: {round(correct * 100 / TOTAL)}%"
    )
    keyboard = {
        "inline_keyboard": [
            [{"text": "🔁 ابدأ من الأول", "callback_data": "abat:start"}],
            BACK_ROW,
        ]
    }
    return api(
        "sendMessage",
        {"chat_id": chat_id, "text": text, "reply_markup": keyboard},
    )


def start_quiz(chat_id, user_id, reset=False):
    if reset:
        set_progress(user_id, 0, 0, 0, 1)
    else:
        idx, correct, wrong, _ = get_progress(user_id)
        if idx >= TOTAL:
            return api(
                "sendMessage",
                {
                    "chat_id": chat_id,
                    "text": "انت خلصت كل الأسئلة. تحب تبدأ من الأول؟",
                    "reply_markup": {
                        "inline_keyboard": [
                            [{"text": "🔁 ابدأ من الأول", "callback_data": "abat:start"}],
                            BACK_ROW,
                        ]
                    },
                },
            )
        set_progress(user_id, idx, correct, wrong, 1)
    idx, correct, wrong, _ = get_progress(user_id)
    api(
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": (
                f"يلا نبدأ من سؤال {idx + 1} من {TOTAL} 👇\n"
                "كل سؤال بيتبعت لوحده، وبعد ما تجاوب هتلاقي الإجابة الصح في الشرح.\n"
                "تقدر توقف في أي وقت بزر «وقف الاختبار»."
            ),
            "reply_markup": QUIZ_CONTROLS,
        },
    )
    return send_question(chat_id, user_id)


def stop_quiz(chat_id, user_id):
    idx, correct, wrong, _ = get_progress(user_id)
    set_progress(user_id, idx, correct, wrong, 0)
    keyboard = {
        "inline_keyboard": [
            [{"text": "⏩ كمّل من حيث وقفت", "callback_data": "abat:resume"}],
            [{"text": "🔁 من الأول", "callback_data": "abat:start"}],
            BACK_ROW,
        ]
    }
    return api(
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": "وقفنا الاختبار ⏸\n" + score_text(user_id),
            "reply_markup": keyboard,
        },
    )


def check_site(url, timeout=8):
    try:
        r = requests.get(url, timeout=timeout, allow_redirects=True)
        if r.status_code < 400:
            return "شغال ✅"
        return f"رد بكود {r.status_code} ⚠️"
    except requests.exceptions.Timeout:
        return "مش بيرد دلوقتي — غالباً بيصحى من النوم، جرّب تاني بعد شوية ⏳"
    except requests.RequestException:
        return "مش متاح دلوقتي ❌"


# ---------------------------------------------------------------- handlers

TOPONE_KEYBOARD = {
    "inline_keyboard": [
        [{"text": "⬇️ تحميل من لينك", "callback_data": "topone:download"}],
        [{"text": "افتح Musllim Top One", "url": LINKS["topone"]}],
        BACK_ROW,
    ]
}

URL_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)


def looks_like_url(text):
    return bool(URL_RE.match((text or "").strip()))


def pick_formats(formats):
    items = [f for f in (formats or []) if f.get("url")]
    videos = [f for f in items if f.get("vcodec") and f.get("vcodec") != "none"]
    audios = [
        f
        for f in items
        if (not f.get("vcodec") or f.get("vcodec") == "none")
        and f.get("acodec")
        and f.get("acodec") != "none"
    ]
    videos.sort(key=lambda f: int(f.get("height") or 0), reverse=True)
    under = [v for v in videos if int(v.get("height") or 0) <= 720]
    return {"video": (under or videos or [None])[0], "audio": (audios or [None])[0]}


def resolve_link(url):
    try:
        r = requests.post(
            f"{YTDLP}resolve",
            json={"url": url},
            headers={"Accept": "application/json"},
            timeout=12,
        )
        if r.status_code >= 400:
            return None
        data = r.json()
        if not isinstance(data, dict) or not data.get("formats"):
            return None
        picked = pick_formats(data["formats"])
        picked["title"] = data.get("title") or ""
        return picked
    except requests.RequestException:
        return None


def handle_download(chat_id, url):
    api("sendMessage", {"chat_id": chat_id, "text": "جاري التحضير… ⏳"})
    found = resolve_link(url)
    if not found or (not found.get("video") and not found.get("audio")):
        return api(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": "السيرفر مش راضي يجيب اللينك ده دلوقتي.\nجرّب تفتحه من موقع Musllim Top One:",
                "reply_markup": {
                    "inline_keyboard": [
                        [{"text": "افتح Musllim Top One", "url": LINKS["topone"]}],
                        [{"text": "🔁 جرّب لينك تاني", "callback_data": "topone:download"}],
                        BACK_ROW,
                    ]
                },
            },
        )
    rows = []
    video = found.get("video")
    audio = found.get("audio")
    if video:
        label = f"🎬 فيديو ({video['height']}p)" if video.get("height") else "🎬 فيديو"
        rows.append([{"text": label, "url": video["url"]}])
    if audio:
        rows.append([{"text": "🎵 صوت", "url": audio["url"]}])
    rows.append([{"text": "🔁 لينك تاني", "callback_data": "topone:download"}])
    rows.append(BACK_ROW)
    title = (found.get("title") or "").strip()
    text = (title + "\n" if title else "") + "تحميل جاهز 👇"
    return api(
        "sendMessage",
        {"chat_id": chat_id, "text": text, "reply_markup": {"inline_keyboard": rows}},
    )


def handle_message(msg):
    chat_id = msg["chat"]["id"]
    user_id = msg["from"]["id"]
    text = (msg.get("text") or "").strip()

    if text.startswith("/start") or text.startswith("/menu"):
        return send_main_menu(chat_id)
    if looks_like_url(text):
        return handle_download(chat_id, text)
    if text.startswith("/stop"):
        return stop_quiz(chat_id, user_id)
    if text.startswith("/abat"):
        return abat_menu(chat_id, user_id)
    if text:
        return send_main_menu(chat_id, text="اختار من المنيو 👇")


def handle_callback(cb):
    chat_id = cb["message"]["chat"]["id"]
    message_id = cb["message"]["message_id"]
    user_id = cb["from"]["id"]
    data = cb.get("data") or ""

    api("answerCallbackQuery", {"callback_query_id": cb["id"]})

    if data == "menu":
        return send_main_menu(chat_id, message_id)
    if data == "abat":
        return abat_menu(chat_id, user_id, message_id)
    if data == "abat:start":
        return start_quiz(chat_id, user_id, reset=True)
    if data == "abat:resume":
        return start_quiz(chat_id, user_id, reset=False)
    if data == "abat:score":
        return show(chat_id, score_text(user_id), QUIZ_CONTROLS, message_id)
    if data == "abat:stop":
        return stop_quiz(chat_id, user_id)
    if data == "topone:download":
        return show(
            chat_id,
            "⬇️ ابعت اللينك اللي عايز تنزله (يوتيوب، تيك توك، إنستجرام…).\n"
            "هحاول أرجّعلك لينك التحميل المباشر على طول.",
            {"inline_keyboard": [BACK_ROW]},
            message_id,
        )
    if data == "topone":
        keyboard = TOPONE_KEYBOARD
        return show(
            chat_id,
            "⬇️ Download — Musllim Top One\n"
            f"{LINKS['topone']}\n\n"
            f"الحالة: {TOPONE_STATUS}\n\n"
            "اللي لسه:\n"
            "• فيديو يوتيوب محتاج كوكيز\n"
            "• Railway المجاني بينتهي حوالي 10/1/2027\n\n"
            "السيرفرات المساعدة:\n"
            "• musllim-cobalt.onrender.com\n"
            "• musllim-ytdlp.onrender.com\n"
            "• musllim-ytdlp-production.up.railway.app",
            keyboard,
            message_id,
        )
    if data == "domino":
        keyboard = {
            "inline_keyboard": [
                [{"text": "🎲 العب دومينو", "url": LINKS["domino"]}],
                [{"text": "🔁 اللينك الاحتياطي", "url": LINKS["domino_backup"]}],
                BACK_ROW,
            ]
        }
        return show(
            chat_id,
            "🎲 Musllim Domino\n"
            f"الأساسي: {LINKS['domino']}\n"
            f"الاحتياطي: {LINKS['domino_backup']}\n"
            "لو الأساسي مش فاتح، استخدم الاحتياطي.",
            keyboard,
            message_id,
        )
    if data == "aichat":
        keyboard = {
            "inline_keyboard": [
                [{"text": "💬 افتح AI Chat", "url": LINKS["aichat"]}],
                BACK_ROW,
            ]
        }
        return show(
            chat_id,
            "💬 AI Chat\n"
            f"{LINKS['aichat']}\n"
            "اضغط الزرار وابدأ الشات.",
            keyboard,
            message_id,
        )


def handle_poll_answer(ans):
    poll_id = ans.get("poll_id")
    entry = PENDING.get(poll_id)
    if not entry:
        return
    user_id = ans["user"]["id"]
    if user_id != entry["user_id"]:
        return
    PENDING.pop(poll_id, None)

    idx = entry["idx"]
    chat_id = entry["chat_id"]
    correct_option = int(QUESTIONS[idx]["correct"])
    chosen = [int(o) for o in (ans.get("option_ids") or [])]
    ok = chosen == [correct_option]

    saved_idx, correct, wrong, active = get_progress(user_id)
    if saved_idx == idx:
        correct += 1 if ok else 0
        wrong += 0 if ok else 1
        saved_idx = idx + 1
        set_progress(user_id, saved_idx, correct, wrong, active)

    if not active:
        return

    answered = saved_idx
    if answered % 10 == 0 and answered < TOTAL:
        api(
            "sendMessage",
            {
                "chat_id": chat_id,
                "text": f"سؤال {answered}/{TOTAL} — صح {correct} ✅ | غلط {wrong} ❌",
                "reply_markup": QUIZ_CONTROLS,
            },
        )
    if answered >= TOTAL:
        return finish(chat_id, user_id)
    return send_question(chat_id, user_id)


def handle_update(update):
    if "message" in update:
        return handle_message(update["message"])
    if "callback_query" in update:
        return handle_callback(update["callback_query"])
    if "poll_answer" in update:
        return handle_poll_answer(update["poll_answer"])


# ---------------------------------------------------------------- runtime

def poll_loop():
    if not BOT_TOKEN:
        log.error("No TELEGRAM_BOT_TOKEN set; idle until it is configured.")
        while True:
            time.sleep(60)

    api("deleteWebhook", {"drop_pending_updates": False})
    api(
        "setMyCommands",
        {
            "commands": [
                {"command": "start", "description": "المنيو"},
                {"command": "menu", "description": "المنيو"},
                {"command": "abat", "description": "اختبار ABAT"},
                {"command": "stop", "description": "إيقاف الاختبار"},
            ]
        },
    )
    log.info("Polling started (bot ready, %s questions)", TOTAL)

    offset = None
    while True:
        payload = {"timeout": 25, "allowed_updates": ["message", "callback_query", "poll_answer"]}
        if offset is not None:
            payload["offset"] = offset
        try:
            r = requests.post(f"{API}/getUpdates", json=payload, timeout=40)
            data = r.json()
        except Exception as exc:  # noqa: BLE001 - keep the loop alive
            log.warning("getUpdates failed: %s", exc)
            time.sleep(3)
            continue
        if not data.get("ok"):
            log.warning("getUpdates not ok: %s", data)
            time.sleep(5 if data.get("error_code") == 409 else 3)
            continue
        for update in data.get("result", []):
            offset = update["update_id"] + 1
            try:
                handle_update(update)
            except Exception:  # noqa: BLE001 - one bad update must not stop the bot
                log.exception("update handling failed")


class HealthHandler(BaseHTTPRequestHandler):
    def _ok(self, body=b"OK"):
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        self._ok()

    def do_HEAD(self):  # noqa: N802
        self._ok()

    def log_message(self, *args):
        pass


def serve_health():
    server = ThreadingHTTPServer(("0.0.0.0", PORT), HealthHandler)
    log.info("Health server on :%s", PORT)
    server.serve_forever()


def main():
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    threading.Thread(target=serve_health, daemon=True).start()
    poll_loop()


if __name__ == "__main__":
    main()
