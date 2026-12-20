// Musllim_bot — Telegram webhook handler for Netlify Functions.
// Menu: ABAT (150 quiz polls) / Musllim Top One / Domino / AI Chat.

import { getStore } from "@netlify/blobs";
import QUESTIONS from "../../questions.json" with { type: "json" };

const TOKEN = process.env.TELEGRAM_BOT_TOKEN || "";
const API = `https://api.telegram.org/bot${TOKEN}`;
const TOTAL = QUESTIONS.length;

const LINKS = {
  topone: "https://musllim-download.onrender.com",
  domino: "https://domino-game-transfer.onrender.com",
  dominoBackup: "https://musllim-domino.netlify.app",
  aichat: "https://ai-open-chat.onrender.com",
};

const YTDLP = process.env.YTDLP_BASE || "https://musllim-ytdlp.onrender.com/";

const TOPONE_STATUS =
  "شغال على يوتيوب 1080p و TikTok و Instagram و Facebook و X و Vimeo و Dailymotion و SoundCloud.";

const MAIN_MENU = {
  inline_keyboard: [
    [
      { text: "ABAT", callback_data: "abat" },
      { text: "Download", callback_data: "topone" },
    ],
    [
      { text: "Domino", callback_data: "domino" },
      { text: "AI Chat", callback_data: "aichat" },
    ],
    [{ text: "Instinct", url: "https://t.me/instinct_telegram_bot" }],
  ],
};

const QUIZ_CONTROLS = {
  inline_keyboard: [
    [{ text: "⏹ وقف الاختبار", callback_data: "abat:stop" }],
    [{ text: "⬅️ المنيو", callback_data: "menu" }],
  ],
};

const BACK_ROW = [{ text: "⬅️ رجوع للمنيو", callback_data: "menu" }];

const TOPONE_KEYBOARD = {
  inline_keyboard: [
    [{ text: "⬇️ تحميل من لينك", callback_data: "topone:download" }],
    [{ text: "افتح Musllim Top One", url: LINKS.topone }],
    BACK_ROW,
  ],
};

function looksLikeUrl(text) {
  return /^https?:\/\/\S+$/i.test(String(text || "").trim());
}

function pickFormats(formats) {
  const list = (formats || []).filter((f) => f && f.url);
  const videos = list.filter((f) => f.vcodec && f.vcodec !== "none");
  const audios = list.filter((f) => (!f.vcodec || f.vcodec === "none") && f.acodec && f.acodec !== "none");
  const byHeight = (a, b) => (Number(b.height) || 0) - (Number(a.height) || 0);
  const under = videos.filter((v) => (Number(v.height) || 0) <= 720).sort(byHeight);
  const video = under[0] || videos.sort(byHeight)[0] || null;
  const audio = audios[0] || null;
  return { video, audio };
}

async function resolveLink(url) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 12000);
  try {
    const res = await fetch(`${YTDLP}resolve`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Accept: "application/json" },
      body: JSON.stringify({ url }),
      signal: controller.signal,
    });
    if (!res.ok) return null;
    const data = await res.json();
    if (!data || !Array.isArray(data.formats) || !data.formats.length) return null;
    return { ...pickFormats(data.formats), title: data.title || "" };
  } catch (err) {
    console.error("resolve failed", err);
    return null;
  } finally {
    clearTimeout(timer);
  }
}

async function startDownload(chatId, messageId) {
  return show(
    chatId,
    "⬇️ ابعت اللينك اللي عايز تنزله (يوتيوب، تيك توك، إنستجرام…).\n" +
      "هحاول أرجّعلك لينك التحميل المباشر على طول.",
    { inline_keyboard: [BACK_ROW] },
    messageId,
  );
}

async function handleDownload(chatId, userId, url) {
  await tg("sendMessage", { chat_id: chatId, text: "جاري التحضير… ⏳" });
  const found = await resolveLink(url);
  if (!found || (!found.video && !found.audio)) {
    return tg("sendMessage", {
      chat_id: chatId,
      text:
        "السيرفر مش راضي يجيب اللينك ده دلوقتي.\n" +
        "جرّب تفتحه من موقع Musllim Top One:",
      reply_markup: {
        inline_keyboard: [
          [{ text: "افتح Musllim Top One", url: LINKS.topone }],
          [{ text: "🔁 جرّب لينك تاني", callback_data: "topone:download" }],
          BACK_ROW,
        ],
      },
    });
  }
  const rows = [];
  if (found.video) {
    const label = found.video.height ? `🎬 فيديو (${found.video.height}p)` : "🎬 فيديو";
    rows.push([{ text: label, url: found.video.url }]);
  }
  if (found.audio) rows.push([{ text: "🎵 صوت", url: found.audio.url }]);
  rows.push([{ text: "🔁 لينك تاني", callback_data: "topone:download" }]);
  rows.push(BACK_ROW);
  const title = found.title ? `${found.title}\n` : "";
  return tg("sendMessage", {
    chat_id: chatId,
    text: `${title}تحميل جاهز 👇`,
    reply_markup: { inline_keyboard: rows },
  });
}

function shorten(text, limit) {
  const value = String(text || "").trim();
  return value.length <= limit ? value : value.slice(0, limit - 1).trimEnd() + "…";
}

async function tg(method, payload) {
  if (!TOKEN) {
    console.error("TELEGRAM_BOT_TOKEN is missing");
    return null;
  }
  try {
    const res = await fetch(`${API}/${method}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload || {}),
    });
    const data = await res.json();
    if (!data.ok) console.error(method, "failed", JSON.stringify(data));
    return data.ok ? data.result : null;
  } catch (err) {
    console.error(method, "error", err);
    return null;
  }
}

function progressStore() {
  return getStore({ name: "musllim-progress", consistency: "strong" });
}

async function getProgress(userId) {
  const store = progressStore();
  const saved = await store.get(`user:${userId}`, { type: "json" });
  return saved || { idx: 0, correct: 0, wrong: 0, active: 0 };
}

async function setProgress(userId, progress) {
  await progressStore().setJSON(`user:${userId}`, progress);
}

async function show(chatId, text, keyboard, messageId) {
  if (messageId) {
    const edited = await tg("editMessageText", {
      chat_id: chatId,
      message_id: messageId,
      text,
      reply_markup: keyboard,
      disable_web_page_preview: true,
    });
    if (edited) return edited;
  }
  return tg("sendMessage", {
    chat_id: chatId,
    text,
    reply_markup: keyboard,
    disable_web_page_preview: true,
  });
}

function mainMenu(chatId, messageId, text) {
  return show(
    chatId,
    text || "أهلاً بيك في Musllim 👋\nاختار من المنيو:",
    MAIN_MENU,
    messageId,
  );
}

async function abatMenu(chatId, userId, messageId) {
  const p = await getProgress(userId);
  const lines = ["قسم ABAT — 150 سؤال اختيار من متعدد."];
  if (p.idx || p.correct || p.wrong) {
    lines.push(
      `آخر موقف: سؤال ${Math.min(p.idx + 1, TOTAL)} من ${TOTAL} — صح ${p.correct} ✅ / غلط ${p.wrong} ❌`,
    );
  }
  if (p.idx >= TOTAL) lines.push("خلصت كل الأسئلة، تقدر تبدأ من الأول تاني.");
  const resumeLabel = p.idx < TOTAL ? "⏩ كمّل من حيث وقفت" : "⏩ كمّل (خلصت كل الأسئلة)";
  return show(
    chatId,
    lines.join("\n"),
    {
      inline_keyboard: [
        [{ text: "▶️ ابدأ من الأول", callback_data: "abat:start" }],
        [{ text: resumeLabel, callback_data: "abat:resume" }],
        [{ text: "📊 نتيجتي", callback_data: "abat:score" }],
        BACK_ROW,
      ],
    },
    messageId,
  );
}

function scoreText(p) {
  let text =
    `نتيجتك في ABAT:\n` +
    `✅ صح: ${p.correct}\n` +
    `❌ غلط: ${p.wrong}\n` +
    `اتجاوب: ${p.correct + p.wrong} من ${TOTAL}`;
  if (p.idx < TOTAL) text += `\nواقف عند سؤال ${p.idx + 1}.`;
  return text;
}

async function sendQuestion(chatId, userId) {
  const p = await getProgress(userId);
  if (p.idx >= TOTAL) return finish(chatId, userId, p);
  const q = QUESTIONS[p.idx];
  const poll = await tg("sendPoll", {
    chat_id: chatId,
    question: shorten(q.q, 300),
    options: q.options.map((o) => shorten(o, 100)),
    type: "quiz",
    correct_option_id: Number(q.correct),
    explanation: shorten(q.exp || "", 200),
    is_anonymous: false,
    allows_multiple_answers: false,
  });
  if (!poll) {
    await tg("sendMessage", {
      chat_id: chatId,
      text: "حصلت مشكلة في إرسال السؤال. اضغط «كمّل من حيث وقفت» وجرّب تاني.",
      reply_markup: QUIZ_CONTROLS,
    });
    return null;
  }
  await progressStore().setJSON(
    `poll:${poll.poll_id}`,
    { user_id: userId, idx: p.idx, chat_id: chatId },
    { metadata: {} },
  );
  return poll;
}

async function finish(chatId, userId, progress) {
  const p = progress || (await getProgress(userId));
  const done = { ...p, idx: TOTAL, active: 0 };
  await setProgress(userId, done);
  const percent = Math.round((done.correct * 100) / TOTAL);
  return tg("sendMessage", {
    chat_id: chatId,
    text:
      `خلصت الـ${TOTAL} سؤال 🎉\n` +
      `✅ صح: ${done.correct}\n` +
      `❌ غلط: ${done.wrong}\n` +
      `النسبة: ${percent}%`,
    reply_markup: {
      inline_keyboard: [
        [{ text: "🔁 ابدأ من الأول", callback_data: "abat:start" }],
        BACK_ROW,
      ],
    },
  });
}

async function startQuiz(chatId, userId, reset) {
  let p = await getProgress(userId);
  if (reset) {
    p = { idx: 0, correct: 0, wrong: 0, active: 1 };
  } else {
    if (p.idx >= TOTAL) {
      return tg("sendMessage", {
        chat_id: chatId,
        text: "انت خلصت كل الأسئلة. تحب تبدأ من الأول؟",
        reply_markup: {
          inline_keyboard: [
            [{ text: "🔁 ابدأ من الأول", callback_data: "abat:start" }],
            BACK_ROW,
          ],
        },
      });
    }
    p = { ...p, active: 1 };
  }
  await setProgress(userId, p);
  await tg("sendMessage", {
    chat_id: chatId,
    text:
      `يلا نبدأ من سؤال ${p.idx + 1} من ${TOTAL} 👇\n` +
      "كل سؤال بيتبعت لوحده، وبعد ما تجاوب هتلاقي الإجابة الصح في الشرح.\n" +
      "تقدر توقف في أي وقت بزر «وقف الاختبار».",
    reply_markup: QUIZ_CONTROLS,
  });
  return sendQuestion(chatId, userId);
}

async function stopQuiz(chatId, userId) {
  const p = await getProgress(userId);
  const stopped = { ...p, active: 0 };
  await setProgress(userId, stopped);
  return tg("sendMessage", {
    chat_id: chatId,
    text: "وقفنا الاختبار ⏸\n" + scoreText(stopped),
    reply_markup: {
      inline_keyboard: [
        [{ text: "⏩ كمّل من حيث وقفت", callback_data: "abat:resume" }],
        [{ text: "🔁 من الأول", callback_data: "abat:start" }],
        BACK_ROW,
      ],
    },
  });
}

async function handleMessage(msg) {
  const chatId = msg.chat.id;
  const userId = msg.from.id;
  const text = (msg.text || "").trim();

  if (looksLikeUrl(text)) {
    return handleDownload(chatId, userId, text);
  }
  if (text.startsWith("/start") || text.startsWith("/menu")) return mainMenu(chatId);
  if (text.startsWith("/stop")) return stopQuiz(chatId, userId);
  if (text.startsWith("/abat")) return abatMenu(chatId, userId);
  if (text) return mainMenu(chatId, null, "اختار من المنيو 👇");
}

async function handleCallback(cb) {
  const chatId = cb.message.chat.id;
  const messageId = cb.message.message_id;
  const userId = cb.from.id;
  const data = cb.data || "";

  await tg("answerCallbackQuery", { callback_query_id: cb.id });

  if (data === "menu") return mainMenu(chatId, messageId);
  if (data === "abat") return abatMenu(chatId, userId, messageId);
  if (data === "abat:start") return startQuiz(chatId, userId, true);
  if (data === "abat:resume") return startQuiz(chatId, userId, false);
  if (data === "abat:score") {
    return show(chatId, scoreText(await getProgress(userId)), QUIZ_CONTROLS, messageId);
  }
  if (data === "abat:stop") return stopQuiz(chatId, userId);
  if (data === "topone:download") return startDownload(chatId, messageId);
  if (data === "topone") {
    return show(
      chatId,
      "⬇️ Download — Musllim Top One\n" +
        `${LINKS.topone}\n\n` +
        `الحالة: ${TOPONE_STATUS}\n\n` +
        "اللي لسه:\n" +
        "• فيديو يوتيوب محتاج كوكيز\n" +
        "• Railway المجاني بينتهي حوالي 10/1/2027\n\n" +
        "السيرفرات المساعدة:\n" +
        "• musllim-cobalt.onrender.com\n" +
        "• musllim-ytdlp.onrender.com\n" +
        "• musllim-ytdlp-production.up.railway.app\n\n" +
        "عايز تنزّل حاجة؟ ابعت اللينك من زر «تحميل من لينك».",
      TOPONE_KEYBOARD,
      messageId,
    );
  }
  if (data === "domino") {
    return show(
      chatId,
      "🎲 Musllim Domino\n" +
        `الأساسي: ${LINKS.domino}\n` +
        `الاحتياطي: ${LINKS.dominoBackup}\n` +
        "لو الأساسي مش فاتح، استخدم الاحتياطي.",
      {
        inline_keyboard: [
          [{ text: "🎲 العب دومينو", url: LINKS.domino }],
          [{ text: "🔁 اللينك الاحتياطي", url: LINKS.dominoBackup }],
          BACK_ROW,
        ],
      },
      messageId,
    );
  }
  if (data === "aichat") {
    return show(
      chatId,
      "💬 AI Chat\n" + `${LINKS.aichat}\n` + "اضغط الزرار وابدأ الشات.",
      {
        inline_keyboard: [
          [{ text: "💬 افتح AI Chat", url: LINKS.aichat }],
          BACK_ROW,
        ],
      },
      messageId,
    );
  }
}

async function handlePollAnswer(answer) {
  const store = progressStore();
  const pollId = answer.poll_id;
  const entry = await store.get(`poll:${pollId}`, { type: "json" });
  if (!entry) return;
  const userId = answer.user.id;
  if (userId !== entry.user_id) return;
  await store.delete(`poll:${pollId}`);

  const p = await getProgress(userId);
  const chosen = (answer.option_ids || []).map(Number);
  const isCorrect = chosen.length === 1 && chosen[0] === Number(QUESTIONS[entry.idx].correct);

  let next = p;
  if (p.idx === entry.idx) {
    next = {
      idx: entry.idx + 1,
      correct: p.correct + (isCorrect ? 1 : 0),
      wrong: p.wrong + (isCorrect ? 0 : 1),
      active: p.active,
    };
    await setProgress(userId, next);
  }

  if (!next.active) return;
  if (next.idx % 10 === 0 && next.idx < TOTAL) {
    await tg("sendMessage", {
      chat_id: entry.chat_id,
      text: `سؤال ${next.idx}/${TOTAL} — صح ${next.correct} ✅ | غلط ${next.wrong} ❌`,
      reply_markup: QUIZ_CONTROLS,
    });
  }
  if (next.idx >= TOTAL) return finish(entry.chat_id, userId, next);
  return sendQuestion(entry.chat_id, userId);
}

async function handleUpdate(update) {
  if (update.message) return handleMessage(update.message);
  if (update.callback_query) return handleCallback(update.callback_query);
  if (update.poll_answer) return handlePollAnswer(update.poll_answer);
}

export default async (req) => {
  if (req.method !== "POST") {
    return new Response("Musllim bot is running", { status: 200 });
  }
  const secret = process.env.TELEGRAM_WEBHOOK_SECRET;
  if (secret && req.headers.get("x-telegram-bot-api-secret-token") !== secret) {
    return new Response("forbidden", { status: 403 });
  }
  try {
    const update = await req.json();
    await handleUpdate(update);
  } catch (err) {
    console.error("update failed", err);
  }
  return new Response("ok", { status: 200 });
};

export const config = { path: "/telegram" };
