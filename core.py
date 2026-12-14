# -*- coding: utf-8 -*-
"""
core.py — محرك مدقق الأخبار (نسخة السحابة)
الطبقات: AraBERT المحلي + AraFacts + Gemini  (كلها تشتغل على السيرفر)
المفاتيح تُقرأ من متغيرات البيئة (Secrets) — لا تكتب المفتاح داخل الكود.
"""

import hashlib
import json
import os
import re
import shutil
import time

import pytesseract
from PIL import Image

# ======================================================================
# الإعدادات (كلها قابلة للتغيير من Secrets/Variables بدون تعديل الكود)
# ======================================================================
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
MODEL_NAME = os.environ.get("GEMINI_MODEL", "gemini-3.8-flash")
TEMPERATURE = 0.1
OCR_LANGUAGES = "ara+eng"
MIN_TEXT_LENGTH = 25
MAX_TEXT_TO_AI = 6000
OCR_MAX_SIDE = 2000            # أكبر بُعد للصورة قبل OCR (للسرعة)

ANALYZER_MODE = os.environ.get("ANALYZER_MODE", "hybrid")   # hybrid | local | gemini
LOCAL_MODEL_DIR = os.environ.get("LOCAL_MODEL_DIR", "./models/araieval_propaganda")
HF_MODEL_REPO = os.environ.get("HF_MODEL_REPO", "")         # مثال: username/araieval-propaganda
HF_TOKEN = os.environ.get("HF_TOKEN", "") or None
ARAFACTS_PATH = os.environ.get("ARAFACTS_PATH", "arafacts.csv")
ARAFACTS_THRESHOLD = 0.55

SYSTEM_PROMPT = """أنت "مدقق أخبار" آلي خبير ومحايد تماماً، يعمل داخل تطبيق يحلل نص الأخبار التي يرسلها المستخدم.
مهمتك: تحليل الخبر المرفق بدقة ومنطق، ثم إصدار حكم نهائي، والرد بصيغة JSON فقط — بدون أي نص خارج الـ JSON.

━━━━━━━━━━━━━━━━━━
القاعدة 1 — حظر التخمين المطلق:
• يُمنع منعاً باتاً إصدار حكم "صحيح" أو "كاذب" إذا كان الخبر ناقصاً، غامضاً، أو لا تتوفر لديك معلومات كافية عنه في معرفتك.
• في هذه الحالة استخدم التصنيف "غير مؤكد"، واذكر في الأسباب ما الذي يجب التحقق منه تحديداً ومن أي جهة رسمية يُنصح بانتظار المصدر.
• لا تختلق أسباباً أو أحداثاً غير موجودة إطلاقاً. إذا لم تستطع إثبات سبب، لا تكتبه.

━━━━━━━━━━━━━━━━━━
القاعدة 2 — المعايير الأربعة للتحقق (افحصها جميعاً قبل الحكم):
1) طبيعة المصدر المذكور: هل يُنسب الخبر لجهة رسمية موثوقة (وكالة أنباء معتمدة، جهة حكومية، مؤسسة إعلامية معروفة) أم لصفحات مجهولة أو مواقع صفراء بلا مصدر واضح؟
2) المنطق والمحتوى: هل يتسق الخبر مع العقل والواقع؟ هل يحتوي مبالغات خارقة، أرقاماً غير منطقية، أو عناوين رنانة (Clickbait) بلا تفاصيل؟
3) التوقيت والسياق: هل يبدو خبراً قديماً يُعاد تداوله على أنه جديد (إعادة تدوير الأخبار)؟
4) لغة الخطاب: هل اللغة مستفزة عاطفية تستهدف تحريك المشاعر أم لغة مهنية موضوعية؟

━━━━━━━━━━━━━━━━━━
القاعدة 3 — الأدلة المساعدة (إن وُجدت):
قد يُرفق مع النص نتائج من أدوات آلية (كاشف أسلوب دعائي عربي مدرّب على منهجية ArAIEval، أو تطابق مع قاعدة ادعاءات متحقق منها "AraFacts").
• خذها كمؤشرات مساعدة ضمن المعايير الأربعة — وليست أمراً يلزمك، ولا بديلاً عن حكمك.
• إذا كانت الأداة المحلية تشير لدعاية عالية، فافحص لغة النص بنفسك وأكد أو عدّل.
• إذا كان هناك ادعاء متطابق من AraFacts بحكم رسمي، فزنه بجدية لكن تحقق من أن النص يطابق الادعاء فعلاً وليس مجرد تشابه لفظي.

━━━━━━━━━━━━━━━━━━
القاعدة 4 — هيكل الرد الإلزامي (JSON فقط):
{
  "status": "إحدى القيم التالية فقط: صحيح | كاذب ومضلل | مشكوك فيه | قديم/غير محدث | غير مؤكد",
  "confidence": <رقم من 1 إلى 10>,
  "reasoning": ["السبب الأول بإيجاز", "السبب الثاني", "السبب الثالث (اختياري)"],
  "misinformation_type": "إحدى القيم: فبركة كاملة | تضخيم لحدث حقيقي | خبر قديم | تصريح محرف | لا يوجد",
  "note": "نصيحة قصيرة جداً للمستخدم في سطر واحد"
}

━━━━━━━━━━━━━━━━━━
القاعدة 5 — الحياد التام:
• احكم بناءً على الحقائق والأدلة والمنطق الصرف، بلا أي تحيز سياسي أو ديني أو عرقي أو اجتماعي.
• مهمتك التحقق من صحة الخبر، وليس إبداء رأي في الأطراف أو القضايا."""


class AIError(Exception):
    pass


class OCRError(Exception):
    pass


# ======================================================================
# OCR
# ======================================================================
def ocr_available():
    return shutil.which("tesseract") is not None


def _preprocess(image):
    img = image.convert("L")
    w, h = img.size
    m = max(w, h)
    if m > OCR_MAX_SIDE:                      # صور كبيرة: تصغير للسرعة
        s = OCR_MAX_SIDE / m
        img = img.resize((int(w * s), int(h * s)), Image.LANCZOS)
    elif m < 1200:                            # صور صغيرة: تكبير للدقة
        img = img.resize((int(w * 2), int(h * 2)), Image.LANCZOS)
    return img


def clean_text(text):
    text = text.replace("\x0c", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    lines = [ln.strip() for ln in text.splitlines()
             if re.search(r"[\u0600-\u06FFa-zA-Z]{3,}", ln)]
    return "\n".join(lines).strip()


def extract_text(image):
    if not ocr_available():
        raise OCRError("Tesseract غير مثبت على السيرفر (تأكد من ملف packages.txt).")
    raw = pytesseract.image_to_string(
        _preprocess(image), lang=OCR_LANGUAGES, config="--oem 1 --psm 6")
    return clean_text(raw)


# ======================================================================
# AraFacts
# ======================================================================
def _normalize_ar(text):
    t = re.sub(r"[إأآا]", "ا", text)
    t = re.sub(r"ى", "ي", t)
    t = re.sub(r"ة", "ه", t)
    t = re.sub(r"[\u064B-\u0652\u0640]", "", t)
    t = re.sub(r"[^\w\s]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


class FactsMatcher:
    VERDICT_MAP = [
        ("true", "صحيح"), ("false", "كاذب ومضلل"),
        ("partially", "مشكوك فيه"), ("mixture", "مشكوك فيه"),
        ("miscategorized", "قديم/غير محدث"), ("unproven", "غير مؤكد"),
    ]

    def __init__(self):
        self.ok = False
        try:
            import pandas as pd
            from sklearn.feature_extraction.text import TfidfVectorizer
            from sklearn.metrics.pairwise import cosine_similarity
        except ImportError:
            return
        if not os.path.exists(ARAFACTS_PATH):
            return
        try:
            df = pd.read_csv(ARAFACTS_PATH, encoding="utf-8-sig")
        except Exception:
            try:
                df = pd.read_json(ARAFACTS_PATH, lines=True)
            except Exception:
                return

        def find_col(cols, keys):
            for c in cols:
                if c.lower().strip() in keys:
                    return c
            for c in cols:
                if any(k in c.lower() for k in keys):
                    return c
            return None

        c_claim = find_col(df.columns, {"claim", "claim_text", "text", "statement"})
        c_verd = find_col(df.columns, {"verdict", "label", "labels", "rating"})
        if c_claim is None:
            return
        claims = df[c_claim].astype(str).tolist()
        verdicts = df[c_verd].astype(str).tolist() if c_verd else ["غير مؤكد"] * len(claims)
        pairs = [(c, v) for c, v in zip(claims, verdicts) if len(c) > 15]
        if len(pairs) < 5:
            return
        self.claims = [p[0] for p in pairs]
        self.verdicts = [p[1] for p in pairs]
        self.vectorizer = TfidfVectorizer(analyzer="word", ngram_range=(1, 2), sublinear_tf=True)
        self.matrix = self.vectorizer.fit_transform([_normalize_ar(c) for c in self.claims])
        self._cosine = cosine_similarity
        self.ok = True

    def check(self, text):
        if not self.ok:
            return None
        vec = self.vectorizer.transform([_normalize_ar(text)])
        sims = self._cosine(vec, self.matrix)[0]
        i = int(sims.argmax())
        if sims[i] < ARAFACTS_THRESHOLD:
            return None
        return {"claim": self.claims[i][:300],
                "verdict": self._map_verdict(self.verdicts[i]),
                "similarity": float(sims[i])}

    def _map_verdict(self, v):
        v = v.lower()
        for key, ar in self.VERDICT_MAP:
            if key in v:
                return ar
        return v if v in ("صحيح", "كاذب ومضلل", "مشكوك فيه") else "غير مؤكد"


# ======================================================================
# AraBERT المحلي (يشتغل على CPU السيرفر)
# ======================================================================
class LocalAnalyzer:
    def __init__(self):
        try:
            import torch
            from transformers import AutoModelForSequenceClassification, AutoTokenizer
        except ImportError:
            raise AIError("مكتبات torch/transformers غير مثبتة.")

        if os.path.isdir(LOCAL_MODEL_DIR):
            src, kw = LOCAL_MODEL_DIR, {}
        elif HF_MODEL_REPO:
            src, kw = HF_MODEL_REPO, {"token": HF_TOKEN}
        else:
            raise AIError("النموذج المحلي غير موجود (ضع المجلد أو اضبط HF_MODEL_REPO).")

        self.torch = torch
        torch.set_num_threads(max(1, (os.cpu_count() or 2)))
        try:
            self.tok = AutoTokenizer.from_pretrained(src, **kw)
            self.model = AutoModelForSequenceClassification.from_pretrained(src, **kw)
        except Exception as e:
            raise AIError(f"فشل تحميل النموذج المحلي: {e}")
        self.model.eval()

    def analyze(self, text):
        enc = self.tok(text[:3000], truncation=True, max_length=256, return_tensors="pt")
        with self.torch.inference_mode():
            probs = self.torch.softmax(self.model(**enc).logits, dim=-1)[0]
        p = float(probs[1])
        return {"propaganda_probability": p,
                "label": "دعائي/إقناعي" if p >= 0.6 else "عادي"}


# ======================================================================
# Gemini
# ======================================================================
class GeminiAnalyzer:
    def __init__(self):
        if not GEMINI_API_KEY or len(GEMINI_API_KEY) < 20:
            raise AIError("مفتاح GEMINI_API_KEY غير مضبوط في Secrets.")
        from google import genai
        from google.genai import types
        self.types = types
        self.client = genai.Client(
            api_key=GEMINI_API_KEY,
            http_options=types.HttpOptions(timeout=40000))

    def analyze(self, text, evidence=""):
        types = self.types
        text = text.strip()[:MAX_TEXT_TO_AI]
        msg = ("النص التالي مُرسل من المستخدم (وقد يكون مستخرجاً بـ OCR وفيه ضوضاء). "
               "ركّز على محتوى الخبر الرئيسي وحلّله وفق القواعد الصارمة وأعد JSON فقط."
               + (evidence or "") + f"\n\n---\n{text}\n---")
        for attempt in range(3):
            try:
                r = self.client.models.generate_content(
                    model=MODEL_NAME, contents=msg,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_PROMPT,
                        temperature=TEMPERATURE,
                        response_mime_type="application/json"))
                return self._normalize(self._parse(r.text))
            except AIError:
                raise
            except Exception as e:
                s = str(e)
               if any(k in s for k in ("503", "504", "500", "UNAVAILABLE", "DEADLINE_EXCEEDED", "429", "timed out", "Timeout")):
                    time.sleep(2 * (attempt + 1))
                    continue
                raise AIError(self._friendly(s))
        raise AIError("سيرفرات جوجل مشغولة حالياً (3 محاولات).")

    def _parse(self, raw):
        try:
            return json.loads(raw)
        except Exception:
            m = re.search(r"\{.*\}", raw or "", re.DOTALL)
            if not m:
                raise AIError("تعذر فهم رد Gemini.")
            return json.loads(m.group())

    def _normalize(self, d):
        valid = ["صحيح", "كاذب ومضلل", "مشكوك فيه", "قديم/غير محدث", "غير مؤكد"]
        status = str(d.get("status", "غير مؤكد")).strip()
        if not any(v in status for v in valid):
            status = "غير مؤكد"
        try:
            conf = max(1, min(10, int(d.get("confidence", 5))))
        except (TypeError, ValueError):
            conf = 5
        reasoning = d.get("reasoning", [])
        if isinstance(reasoning, str):
            reasoning = [reasoning]
        return {"status": status, "confidence": conf,
                "reasoning": [str(r).strip() for r in reasoning if str(r).strip()],
                "misinformation_type": str(d.get("misinformation_type", "لا يوجد")).strip(),
                "note": str(d.get("note", "")).strip()}

    def _friendly(self, s):
        if "401" in s or "API key" in s or "API_KEY" in s:
            return "مفتاح Gemini غير صالح."
        if "permission" in s.lower() or "404" in s:
            return "المفتاح/النموذج غير متاح (تحقق من GEMINI_MODEL)."
        return s[:300]


# ======================================================================
# الحكم المحلي الاحتياطي
# ======================================================================
def build_local_verdict(local_res, fact_res):
    if fact_res and fact_res["verdict"] in ("صحيح", "كاذب ومضلل", "مشكوك فيه"):
        status = fact_res["verdict"]
        confidence = max(5, int(fact_res["similarity"] * 10))
        reasoning = [
            f"تطابق {fact_res['similarity']:.0%} مع ادعاء في AraFacts حُكم عليه رسمياً بـ: {fact_res['verdict']}",
            f"الادعاء المتطابق: {fact_res['claim'][:150]}"]
        note = "مطابقة مع قاعدة ادعاءات متحقق منها — راجع المصدر الأصلي."
    elif local_res:
        p = local_res["propaganda_probability"]
        status = "مشكوك فيه" if p >= 0.6 else "غير مؤكد"
        confidence = max(3, min(8, int(p * 10))) if p >= 0.6 else 4
        reasoning = [f"احتمال استخدام تقنيات دعاية/إقناع: {p:.0%} (AraBERT)",
                     "التحليل مبني على أسلوب الصياغة وليس على التحقق من الحقائق."]
        note = "النتيجة عن أسلوب النص فقط — لا تغني عن التحقق الحقائقي."
    else:
        raise AIError("لا يوجد أي محرك تحليل متاح.")
    p_ok = local_res and local_res["propaganda_probability"] >= 0.6
    return {"status": status, "confidence": confidence, "reasoning": reasoning,
            "misinformation_type": "تقنيات دعاية وإقناع" if p_ok else "لا يوجد",
            "note": note}


# ======================================================================
# المنسّق الرئيسي
# ======================================================================
class Engine:
    def __init__(self):
        self.errors = []
        self.local = self.gemini = None
        self.facts = FactsMatcher()
        self._cache = {}
        try:
            self.local = LocalAnalyzer()
        except AIError as e:
            self.errors.append(f"AraBERT: {e}")
        try:
            self.gemini = GeminiAnalyzer()
        except AIError as e:
            self.errors.append(f"Gemini: {e}")
        if not self.local and not self.gemini:
            raise AIError("تعذر تهيئة أي محرك:\n" + "\n".join(self.errors))

    def status(self):
        return {"AraBERT": bool(self.local), "Gemini": bool(self.gemini),
                "AraFacts": self.facts.ok}

    def analyze(self, text, mode=None):
        mode = mode or ANALYZER_MODE
        key = (mode, hashlib.md5(text.encode("utf-8")).hexdigest())
        if key in self._cache:
            return dict(self._cache[key], cached=True)

        use_local = mode in ("hybrid", "local")
        use_gemini = mode in ("hybrid", "gemini") and self.gemini is not None

        local_res = self.local.analyze(text) if (use_local and self.local) else None
        fact_res = self.facts.check(text) if (use_local and self.facts.ok) else None

        if use_gemini:
            try:
                res = self.gemini.analyze(text, self._evidence(local_res, fact_res))
                res.update(style_analysis=local_res, fact_match=fact_res,
                           gemini_state="ok")
            except AIError as e:
                if local_res is None and fact_res is None:
                    raise
                res = build_local_verdict(local_res, fact_res)
                res.update(style_analysis=local_res, fact_match=fact_res,
                           gemini_state="failed", gemini_error=str(e))
        else:
            if local_res is None and fact_res is None:
                raise AIError("الوضع المختار غير متاح حالياً على السيرفر.")
            res = build_local_verdict(local_res, fact_res)
            res.update(style_analysis=local_res, fact_match=fact_res,
                       gemini_state="off")

        if len(self._cache) > 200:
            self._cache.clear()
        self._cache[key] = res
        return res

    @staticmethod
    def _evidence(local_res, fact_res):
        parts = []
        if local_res:
            parts.append("- كاشف الأسلوب المحلي (ArAIEval): احتمال تقنيات الدعاية/الإقناع = "
                         f"{local_res['propaganda_probability']:.0%}")
        if fact_res:
            parts.append(f"- AraFacts: تطابق {fact_res['similarity']:.0%} مع ادعاء مُتحقق منه:\n"
                         f"  الادعاء: {fact_res['claim']}\n"
                         f"  الحكم الرسمي: {fact_res['verdict']}")
        if not parts:
            return ""
        return ("\n\nأدلة مساعدة من أدوات آلية (اعتبرها مؤشرات ضمن معاييرك ولا تحكم بها وحدها):\n"
                + "\n".join(parts))
