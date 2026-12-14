# -*- coding: utf-8 -*-
"""واجهة الويب لمدقق الأخبار — تشتغل على السحابة (Streamlit)"""

import html

import streamlit as st
from PIL import Image

import core

st.set_page_config(page_title="مدقق الأخبار", page_icon="🔍", layout="centered")

STYLES = {
    "صحيح":          {"color": "#1b7a3d", "bg": "#e6f4ea", "emoji": "✅"},
    "كاذب ومضلل":    {"color": "#c62828", "bg": "#fdecea", "emoji": "❌"},
    "مشكوك فيه":     {"color": "#e65100", "bg": "#fff3e0", "emoji": "⚠️"},
    "قديم/غير محدث": {"color": "#8d6e00", "bg": "#fff8e1", "emoji": "🕰️"},
    "غير مؤكد":      {"color": "#37474f", "bg": "#eceff1", "emoji": "❔"},
}

st.markdown("""
<style>
html, body, [class*="css"], .stApp { direction: rtl; text-align: right; }
.block-container { max-width: 760px; padding-top: 1.5rem; }
textarea { direction: rtl; text-align: right; }
.verdict { border-radius: 16px; padding: 20px; text-align: center; margin: 12px 0; }
.verdict .em { font-size: 44px; line-height: 1.1; }
.verdict .st { font-size: 26px; font-weight: 800; margin: 4px 0; }
.verdict .sub { font-size: 14px; color: #444; }
.box { border: 1px solid #d5dde5; border-radius: 12px; padding: 14px 16px;
       margin: 10px 0; background: #fff; color: #222; }
.box h4 { margin: 0 0 8px 0; font-size: 16px; }
.box li { margin-bottom: 6px; }
.g { border-color: #90b4e0; } .g h4 { color: #1565c0; }
.l { border-color: #9fcaa6; } .l h4 { color: #2e7d32; }
.f { border-color: #cdb4e0; } .f h4 { color: #6a1b9a; }
.muted { color: #777; font-size: 13px; }
.warn { color: #c62828; }
</style>
""", unsafe_allow_html=True)


@st.cache_resource(show_spinner="⏳ جاري تحميل النماذج (يحدث مرة واحدة فقط)...")
def get_engine():
    return core.Engine()


def esc(x):
    return html.escape(str(x))


def render(res):
    stt = res.get("status", "غير مؤكد")
    sty = next((v for k, v in STYLES.items() if k in stt), STYLES["غير مؤكد"])
    conf = res.get("confidence", 5)

    st.markdown(
        f"""<div class="verdict" style="background:{sty['bg']}">
        <div class="em">{sty['emoji']}</div>
        <div class="st" style="color:{sty['color']}">الحكم النهائي: {esc(stt)}</div>
        <div class="sub">درجة الثقة: <b>{conf}/10</b></div></div>""",
        unsafe_allow_html=True)
    st.progress(conf / 10)

    # ✨ Gemini
    gs = res.get("gemini_state")
    if gs == "ok":
        items = "".join(f"<li>{esc(r)}</li>" for r in res.get("reasoning", []))
        mis = res.get("misinformation_type", "لا يوجد")
        mis_html = (f"<p><b class='warn'>🎭 طبيعة التضليل: {esc(mis)}</b></p>"
                    if mis and mis != "لا يوجد" else "")
        note = res.get("note", "")
        note_html = f"<p class='muted'>💡 {esc(note)}</p>" if note else ""
        body = f"{mis_html}<ul>{items}</ul>{note_html}"
    elif gs == "failed":
        body = ("<p class='warn'>تعذر الاتصال بـ Gemini في هذا الفحص.<br>"
                "الحكم أعلاه صادر عن النموذج المحلي.</p>"
                f"<p class='muted'>{esc(res.get('gemini_error', ''))}</p>")
    else:
        body = "<p class='muted'>لم تُستخدم هذه الطبقة في هذا الوضع.</p>"
    st.markdown(f"<div class='box g'><h4>✨ رأي Gemini (الحكم المرجعي)</h4>{body}</div>",
                unsafe_allow_html=True)

    # 🤖 AraBERT
    sa = res.get("style_analysis")
    if sa:
        p = sa["propaganda_probability"]
        st.markdown(
            f"<div class='box l'><h4>🤖 رأي AraBERT المحلي</h4>"
            f"<p>التصنيف: <b>{esc(sa['label'])}</b> — احتمال الدعاية/الإقناع: <b>{p:.0%}</b></p>"
            f"<p class='muted'>تقييم آلي لأسلوب الصياغة، رأي ثانٍ مستقل لا يحسم النتيجة وحده.</p></div>",
            unsafe_allow_html=True)
        st.progress(min(1.0, p))
    else:
        st.markdown("<div class='box l'><h4>🤖 رأي AraBERT المحلي</h4>"
                    "<p class='muted'>لم تعمل هذه الطبقة في هذا الفحص.</p></div>",
                    unsafe_allow_html=True)

    # 📚 AraFacts
    fm = res.get("fact_match")
    if fm:
        st.markdown(
            f"<div class='box f'><h4>📚 مطابقة الحقائق (AraFacts)</h4>"
            f"<p>تشابه <b>{fm['similarity']:.0%}</b> مع ادعاء متحقق منه — "
            f"الحكم الرسمي: <b>{esc(fm['verdict'])}</b></p>"
            f"<p class='muted'>{esc(fm['claim'][:200])}</p></div>",
            unsafe_allow_html=True)

    if res.get("cached"):
        st.caption("⚡ نتيجة محفوظة من فحص سابق لنفس النص")


# ====================== الواجهة ======================
st.title("🔍 مدقق الأخبار")
st.caption("الصق نص الخبر أو ارفع صورة (لقطة شاشة) — والتحليل يتم على السحابة.")

try:
    engine = get_engine()
except core.AIError as e:
    st.error(f"تعذر تشغيل المحرك:\n\n{e}")
    st.stop()

with st.sidebar:
    st.header("⚙️ الإعدادات")
    mode_label = st.radio(
        "وضع التحليل",
        ["هجين (AraBERT + Gemini)", "Gemini فقط", "محلي فقط (AraBERT)"],
        index=0)
    mode = {"هجين (AraBERT + Gemini)": "hybrid",
            "Gemini فقط": "gemini",
            "محلي فقط (AraBERT)": "local"}[mode_label]
    st.divider()
    st.subheader("حالة الطبقات")
    for name, ok in engine.status().items():
        st.write(("🟢 " if ok else "🔴 ") + name)
    if engine.errors:
        with st.expander("تفاصيل"):
            for e in engine.errors:
                st.write(e)

tab_text, tab_img = st.tabs(["📝 لصق نص", "🖼️ رفع صورة"])
text = ""

with tab_text:
    typed = st.text_area("نص الخبر", height=200,
                         placeholder="الصق نص الخبر هنا...")
    if typed.strip():
        text = typed.strip()

with tab_img:
    up = st.file_uploader("لقطة شاشة للخبر", type=["png", "jpg", "jpeg", "webp"])
    if up is not None:
        img = Image.open(up)
        st.image(img, use_container_width=True)
        if not text:
            try:
                with st.spinner("جاري استخراج النص من الصورة..."):
                    text = core.extract_text(img)
                if text:
                    with st.expander("النص المستخرج (OCR)"):
                        st.write(text)
            except core.OCRError as e:
                st.error(str(e))

if st.button("🔍 تحقق الآن", type="primary", use_container_width=True):
    if len(text) < core.MIN_TEXT_LENGTH:
        st.warning("النص قصير أو غير موجود. الصق نص خبر كامل أو ارفع صورة واضحة.")
    else:
        try:
            with st.spinner("جاري التحليل..."):
                result = engine.analyze(text, mode=mode)
            render(result)
        except core.AIError as e:
            st.error(f"خطأ في التحليل:\n\n{e}")
        except Exception as e:
            st.error(f"خطأ غير متوقع: {e}")
