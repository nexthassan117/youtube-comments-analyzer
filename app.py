
import streamlit as st
import requests
import re
import json
from collections import Counter

st.set_page_config(
    page_title="محلل تعليقات يوتيوب",
    page_icon="📊",
    layout="centered"
)

st.title("📊 محلل تعليقات YouTube")
st.markdown("### تحليل آراء الجمهور بالذكاء الاصطناعي")
st.write("أدخل رابط فيديو YouTube لتحليل تعليقات الجمهور.")

youtube_key = st.text_input(
    "مفتاح YouTube API",
    type="password"
)

gemini_key = st.text_input(
    "مفتاح Gemini AI",
    type="password"
)

video_url = st.text_input(
    "رابط فيديو YouTube",
    placeholder="https://www.youtube.com/watch?v=..."
)

def get_video_id(url):
    match = re.search(
        r"(?:v=|youtu\.be/|shorts/)([a-zA-Z0-9_-]{11})",
        url
    )
    return match.group(1) if match else None

def get_comments(video_id, api_key):
    comments = []
    next_token = None

    for _ in range(5):
        params = {
            "part": "snippet",
            "videoId": video_id,
            "key": api_key,
            "maxResults": 100,
            "textFormat": "plainText"
        }

        if next_token:
            params["pageToken"] = next_token

        response = requests.get(
            "https://www.googleapis.com/youtube/v3/commentThreads",
            params=params,
            timeout=30
        )

        data = response.json()

        if response.status_code != 200:
            message = data.get("error", {}).get(
                "message", "تعذر جلب التعليقات"
            )
            raise Exception(message)

        for item in data.get("items", []):
            comment = item["snippet"]["topLevelComment"]["snippet"]
            comments.append(comment["textDisplay"])

        next_token = data.get("nextPageToken")

        if not next_token:
            break

    return comments

def analyze_comments(comments, api_key):
    prompt = """
    أنت خبير في تحليل آراء الجمهور باللغة العربية.
    حلل التعليقات التالية وأعد النتيجة باللغة العربية.
    حدد:
    1. ملخص آراء الجمهور.
    2. نسبة الآراء الإيجابية والسلبية والمحايدة.
    3. أهم المواضيع المتكررة.
    4. أبرز نقاط القوة والانتقاد.

    لا تخترع معلومات غير موجودة في التعليقات.

    التعليقات:
    """ + "\n".join(comments[:200])

    url = (
        "https://generativelanguage.googleapis.com/"
        "v1beta/models/gemini-2.5-flash:generateContent"
    )

    response = requests.post(
        url,
        params={"key": api_key},
        json={
            "contents": [{
                "parts": [{"text": prompt}]
            }]
        },
        timeout=90
    )

    data = response.json()

    if response.status_code != 200:
        raise Exception(
            data.get("error", {}).get("message", "خطأ في Gemini")
        )

    return data["candidates"][0]["content"]["parts"][0]["text"]

if st.button("🔍 ابدأ تحليل التعليقات", type="primary"):

    if not youtube_key or not gemini_key or not video_url:
        st.warning("يرجى إدخال جميع المعلومات المطلوبة.")

    else:
        video_id = get_video_id(video_url)

        if not video_id:
            st.error("رابط YouTube غير صحيح.")

        else:
            try:
                with st.spinner("جاري جلب التعليقات..."):
                    comments = get_comments(video_id, youtube_key)

                if not comments:
                    st.warning("لم يتم العثور على تعليقات متاحة.")
                else:
                    st.success(
                        f"تم جلب {len(comments)} تعليق بنجاح!"
                    )

                    st.subheader("💬 عينة من التعليقات")
                    for comment in comments[:5]:
                        st.write("• " + comment)

                    with st.spinner("الذكاء الاصطناعي يحلل الآراء..."):
                        result = analyze_comments(
                            comments, gemini_key
                        )

                    st.divider()
                    st.subheader("🧠 نتيجة التحليل الذكي")
                    st.markdown(result)

            except Exception as error:
                st.error(f"حدث خطأ: {error}")

st.divider()
st.caption("تم إنشاء الموقع باستخدام Python وStreamlit وGemini AI")
