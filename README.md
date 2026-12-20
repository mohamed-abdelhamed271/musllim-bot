# musllim-bot

بوت تيليجرام **@Musllim_bot** — منيو بـ5 أقسام:

| القسم | الوظيفة |
| --- | --- |
| **ABAT** | 150 سؤال اختيار من متعدد كـQuiz polls، نتيجة صح/غلط، ويقدر يبدأ من الأول أو يكمّل من حيث وقف |
| **Download** | معلومات موقع Musllim Top One + استقبال أي لينك وإرجاع أزرار تحميل مباشرة (فيديو 720p / صوت) من API الموقع |
| **Domino** | https://domino-game-transfer.onrender.com والأحتياطي https://musllim-domino.netlify.app |
| **AI Chat** | https://ai-open-chat.onrender.com |
| **Instinct** | https://t.me/instinct_telegram_bot |

كل قسم فيه زر رجوع للمنيو.

## النشر الحالي (Netlify)

- الموقع: https://musllim-bot.netlify.app
- الدالة (webhook): `https://musllim-bot.netlify.app/telegram`
- الكود: `netlify/functions/telegram.mjs` (JS/ESM، webhook بدل long polling) + `public/index.html`.
- التقدم والنتائج محفوظة في **Netlify Blobs** (مفتاح لكل مستخدم).
- أسئلة الـABAT بتتقري من `questions.json` على GitHub (raw) مع كاش في الذاكرة.

### متغيرات البيئة المطلوبة على Netlify

| الاسم | القيمة |
| --- | --- |
| `TELEGRAM_BOT_TOKEN` | توكن البوت من BotFather — **مش في الريبو ولا في الشات** |

اختياري: `YTDLP_BASE` (افتراضيًا `https://musllim-ytdlp.onrender.com/`).

### خطوات ما بعد التوكن

```bash
curl "https://api.telegram.org/bot<TOKEN>/setWebhook?url=https://musllim-bot.netlify.app/telegram"
```

## نسخة Python (اختيارية)

`main.py` نفس المنيو والمنطق لكن بـlong polling — تنفع على استضافة بتشغّل عملية دايمة (Render/VPS). مش مستخدمة في نشر Netlify.

## الملفات

- `netlify/functions/telegram.mjs` — البوت (Netlify Function v2).
- `questions.json` — الـ150 سؤال.
- `netlify.toml`, `package.json`, `public/index.html` — إعدادات النشر.
- `main.py`, `requirements.txt`, `render.yaml` — نسخة Python + إعداد Render (اختياري).
- `.github/workflows/keepalive.yml` — keep-alive لخدمة Render المجانية (مش محتاجها على Netlify).
