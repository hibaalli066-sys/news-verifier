# طريقة رفع المشروع على السحابة (مجاني) — Hugging Face Spaces

## 0) أهم شي أول: غيّر مفتاح Gemini
المفتاح اللي كان مكتوب بالكود صار مكشوف. روح https://aistudio.google.com/apikey
احذفه واصنع مفتاح جديد. المفتاح الجديد **لا تكتبه بالكود** — يُحط بالـ Secrets (الخطوة 3).

## 1) سوّي حساب وSpace
1. سجّل في https://huggingface.co
2. New → Space → الاسم مثلاً `news-verifier` → SDK: **Streamlit** → Hardware: **CPU basic (free)** → Create.

## 2) ارفع الملفات (من Files → Add file → Upload)
- app.py
- core.py
- requirements.txt
- packages.txt
- README.md
- arafacts.csv (إذا عندك)
- مجلد النموذج `models/araieval_propaganda` (انظر الخيارين تحت)

### رفع النموذج المحلي (AraBERT) — اختر واحد:
**أ) الأسهل:** ارفع مجلد `models/araieval_propaganda` كامل داخل الـ Space (ملفات كبيرة تنرفع تلقائي عبر LFS).
**ب) الأفضل:** سوّي Model repo خاص (Private) على Hugging Face وارفع المجلد عليه، وبعدها ضيف بالـ Secrets:
- `HF_MODEL_REPO` = `اسمك/اسم-الموديل`
- `HF_TOKEN` = توكن قراءة (Settings → Access Tokens → Read)

## 3) ضيف الـ Secrets
Space → Settings → Variables and secrets → New secret:
- `GEMINI_API_KEY` = مفتاحك الجديد
- `GEMINI_MODEL` = اسم النموذج اللي يشتغل عندك (مثلاً نفس القيمة اللي كانت بالكود)
- (اختياري) `ANALYZER_MODE` = hybrid

## 4) شغّل
بعد الرفع يبني التطبيق لحاله (5–10 دقايق أول مرة). بعدها يطلع لك رابط
`https://huggingface.co/spaces/اسمك/news-verifier` — افتحه من الموبايل أو أي حاسبة.

## ملاحظات
- الخطة المجانية تنيّم التطبيق بعد فترة عدم استخدام؛ أول فتح بعدها ياخذ دقيقة يصحى.
- ما بقى زر عائم على الشاشة (لأن السيرفر ما يشوف شاشتك): تحط لقطة الشاشة بالموقع أو تلصق النص.
  على الموبايل تصوّر الشاشة وترفعها مباشرة.
