# musllim-bot

بوت تيليجرام @Musllim_bot — منيو بـ4 أقسام:

| القسم | الوظيفة |
| --- | --- |
| **ABAT** | 150 سؤال اختيار من متعدد كـQuiz polls، مع نتيجة صح/غلط، ويقدر يبدأ من الأول أو يكمّل من حيث وقف |
| **Musllim Top One** | لينك https://musllim-download.onrender.com + سطر حالة |
| **Domino** | https://domino-game-transfer.onrender.com والأحتياطي https://musllim-domino.netlify.app |
| **AI Chat** | https://ai-open-chat.onrender.com |

كل قسم فيه زر رجوع للمنيو.

## الملفات

- `main.py` — البوت (long polling على Telegram Bot API + سيرفر صحة صغير على `PORT`).
- `questions.json` — الـ150 سؤال (نص السؤال، الاختيارات، رقم الإجابة الصح، الشرح).
- `render.yaml` — إعداد النشر على Render (Web Service مجاني + Health check).
- `.github/workflows/keepalive.yml` — بينادي على `/health` كل 10 دقايق عشان الخدمة المجانية على Render ما تنامش.

## التوكن

التوكن بيتقرأ من Environment Variable اسمه `TELEGRAM_BOT_TOKEN` — مش مكتوب في أي ملف هنا، وممنوع يتكتب في الريبو أو يتقال في شات.

## النشر على Render

1. Render → New → Blueprint → اختار الريبو ده (أو New → Web Service واختار الريبو).
2. حط `TELEGRAM_BOT_TOKEN` في Environment.
3. Deploy.

## تشغيل محلي

```bash
pip install -r requirements.txt
export TELEGRAM_BOT_TOKEN=...
python main.py
```

ملاحظة: تقدم الاختبار محفوظ في SQLite محلي (`data/musllim.db`). على الخطة المجانية في Render الملف مش دائم، فالتقدم ممكن يرجع لأول سؤال لو الخدمة اتعمل لها redeploy.
