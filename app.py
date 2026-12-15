
import streamlit as st
import requests
import re
import json
import pandas as pd
from collections import Counter
from urllib.parse import urlparse, parse_qs
from io import BytesIO

# ---------------- إعدادات الصفحة ----------------

st.set_page_config(
    page_title="محلل تعليقات يوتيوب الذكي",
    page_icon="📊",
    layout="wide"
)

st.title("📊 محلل تعليقات YouTube الذكي")
st.markdown("### افهم جمهورك باستخدام الذكاء الاصطناعي")

st.write(
    "أدخل رابط الفيديو ومفاتيح API "
    "لتحليل تعليقات الجمهور واستخراج النتائج."
)

# ---------------- الشريط الجانبي ----------------

with st.sidebar:
    st.header("⚙️ إعدادات التحليل")

    youtube_key = st.text_input(
        "YouTube API Key",
        type="password"
    )

    gemini_key = st.text_input(
        "Gemini API Key",
        type="password"
    )

    max_comments = st.select_slider(
        "عدد التعليقات",
        options=[50, 100, 150, 200, 300, 400, 500],
        value=150
    )

    st.info(
        "يتم تحليل التعليقات على دفعات "
        "لتقليل الضغط على واجهة الذكاء الاصطناعي."
    )

# ---------------- رابط الفيديو ----------------

video_url = st.text_input(
    "🔗 رابط فيديو YouTube",
    placeholder="https://www.youtube.com/watch?v=..."
)

# ---------------- استخراج معرف الفيديو ----------------

def get_video_id(url):

    try:
        parsed = urlparse(url.strip())
        host = parsed.netloc.lower()

        if host.endswith("youtu.be"):
            video_id = parsed.path.strip("/").split("/")[0]

        elif host.endswith("youtube.com"):
            if parsed.path == "/watch":
                video_id = parse_qs(
                    parsed.query
                ).get("v", [""])[0]

            elif parsed.path.startswith(("/shorts/", "/embed/", "/live/")):
                video_id = parsed.path.split("/")[2]

            else:
                return None
        else:
            return None

        return video_id if re.fullmatch(
            r"[A-Za-z0-9_-]{11}", video_id
        ) else None

    except Exception:
        return None


# ---------------- جلب التعليقات ----------------

def get_comments(video_id, api_key, limit):

    comments = []
    next_token = None

    while len(comments) < limit:

        params = {
            "part": "snippet",
            "videoId": video_id,
            "key": api_key,
            "maxResults": min(100, limit - len(comments)),
            "textFormat": "plainText",
            "order": "relevance"
        }

        if next_token:
            params["pageToken"] = next_token

        response = requests.get(
            "https://www.googleapis.com/youtube/v3/commentThreads",
            params=params,
            timeout=30
        )

        try:
            data = response.json()
        except ValueError:
            raise Exception("تعذر قراءة استجابة YouTube API")

        if response.status_code != 200:
            message = data.get(
                "error", {}
            ).get("message", "تعذر جلب التعليقات")

            raise Exception(message)

        for item in data.get("items", []):

            snippet = item["snippet"]["topLevelComment"]["snippet"]

            comments.append({
                "comment": snippet.get("textDisplay", ""),
                "author": snippet.get("authorDisplayName", ""),
                "likes": snippet.get("likeCount", 0),
                "date": snippet.get("publishedAt", "")
            })

        next_token = data.get("nextPageToken")

        if not next_token:
            break

    return comments


# ---------------- الاتصال بـ Gemini ----------------

def gemini_request(prompt, api_key):

    url = (
        "https://generativelanguage.googleapis.com/"
        "v1beta/models/gemini-3.5-flash-lite:generateContent"
    )

    response = requests.post(
        url,
        params={"key": api_key},
        json={
            "contents": [{
                "parts": [{"text": prompt}]
            }],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.2
            }
        },
        timeout=120
    )

    try:
        data = response.json()
    except ValueError:
        raise Exception("تعذر قراءة استجابة Gemini")

    if response.status_code != 200:
        message = data.get(
            "error", {}
        ).get("message", "خطأ في Gemini API")

        raise Exception(message)

    try:
        result = data["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(result)

    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
        raise Exception("أعاد Gemini نتيجة غير صالحة بصيغة JSON")


# ---------------- تحليل التعليقات ----------------

def analyze_batch(comments, api_key):

    numbered = [
        {"id": i + 1, "text": item["comment"]}
        for i, item in enumerate(comments)
    ]

    prompt = f"""
أنت خبير في تحليل مشاعر تعليقات يوتيوب باللغة العربية.

حلل كل تعليق بشكل مستقل.

صنف المشاعر إلى واحدة من:
positive
negative
neutral

حدد أيضا:
- سبب التصنيف باختصار باللغة العربية.
- الموضوع الرئيسي للتعليق.
- هل يحتوي على إساءة أو شتائم أو تنمر واضح؟ true أو false.

قواعد مهمة:
1. لا تغير ترتيب المعرفات.
2. لا تخترع تعليقات.
3. لا تعتبر الاختلاف في الرأي إساءة.
4. التعليق غير الواضح يصنف neutral.
5. أعد جميع المعرفات دون حذف.

أعد JSON فقط بهذا الشكل:

{{
  "comments": [
    {{
      "id": 1,
      "sentiment": "positive",
      "reason": "تعليق إيجابي",
      "topic": "جودة المحتوى",
      "is_toxic": false
    }}
  ]
}}

التعليقات:
{json.dumps(numbered, ensure_ascii=False)}
"""

    result = gemini_request(prompt, api_key)

    if not isinstance(result, dict):
        raise Exception("أعاد Gemini نتيجة بصيغة غير متوقعة")

    comments_out = result.get("comments", [])

    return comments_out if isinstance(comments_out, list) else []


# ---------------- تحليل شامل للجمهور ----------------

def generate_insights(results, api_key):

    sample = [
        {
            "sentiment": x["sentiment"],
            "topic": x["topic"],
            "comment": x["comment"]
        }
        for x in results[:100]
import streamlit as st
import requests
import re
import json
import pandas as pd
from collections import Counter
from urllib.parse import urlparse, parse_qs
from io import BytesIO

# ---------------- إعدادات الصفحة ----------------

st.set_page_config(
    page_title="محلل تعليقات يوتيوب الذكي",
    page_icon="📊",
    layout="wide"
)

st.title("📊 محلل تعليقات YouTube الذكي")
st.markdown("### افهم جمهورك باستخدام الذكاء الاصطناعي")

st.write(
    "أدخل رابط الفيديو ومفتاح Gemini "
    "لتحليل تعليقات الجمهور واستخراج النتائج."
)

st.caption(
    "مفتاح YouTube اختياري. بدونه تُجلب عينة من التعليقات "
    "(حتى 20 تعليقًا) من مصدر عام؛ ومع المفتاح تُجلب حتى الحد الذي تختاره."
)

# ---------------- الشريط الجانبي ----------------

with st.sidebar:
    st.header("⚙️ إعدادات التحليل")

    youtube_key = st.text_input(
        "YouTube API Key (اختياري)",
        type="password"
    )

    st.caption(
        "اتركه فارغًا لتعمل الأداة بمفتاح Gemini وحده: "
        "حينها تُجلب عينة من التعليقات من مصدر عام."
    )

    gemini_key = st.text_input(
        "Gemini API Key",
        type="password"
    )

    max_comments = st.select_slider(
        "عدد التعليقات",
        options=[50, 100, 150, 200, 300, 400, 500],
        value=150
    )

    st.info(
        "يتم تحليل التعليقات على دفعات "
        "لتقليل الضغط على واجهة الذكاء الاصطناعي."
    )

# ---------------- رابط الفيديو ----------------

video_url = st.text_input(
    "🔗 رابط فيديو YouTube",
    placeholder="https://www.youtube.com/watch?v=..."
)

# ---------------- استخراج معرف الفيديو ----------------

def get_video_id(url):

    try:
        parsed = urlparse(url.strip())
        host = parsed.netloc.lower()

        if host.endswith("youtu.be"):
            video_id = parsed.path.strip("/").split("/")[0]

        elif host.endswith("youtube.com"):
            if parsed.path == "/watch":
                video_id = parse_qs(
                    parsed.query
                ).get("v", [""])[0]

            elif parsed.path.startswith(("/shorts/", "/embed/", "/live/")):
                video_id = parsed.path.split("/")[2]

            else:
                return None
        else:
            return None

        return video_id if re.fullmatch(
            r"[A-Za-z0-9_-]{11}", video_id
        ) else None

    except Exception:
        return None


# ---------------- جلب التعليقات ----------------

def get_comments(video_id, api_key, limit):

    comments = []
    next_token = None

    while len(comments) < limit:

        params = {
            "part": "snippet",
            "videoId": video_id,
            "key": api_key,
            "maxResults": min(100, limit - len(comments)),
            "textFormat": "plainText",
            "order": "relevance"
        }

        if next_token:
            params["pageToken"] = next_token

        response = requests.get(
            "https://www.googleapis.com/youtube/v3/commentThreads",
            params=params,
            timeout=30
        )

        try:
            data = response.json()
        except ValueError:
            raise Exception("تعذر قراءة استجابة YouTube API")

        if response.status_code != 200:
            message = data.get(
                "error", {}
            ).get("message", "تعذر جلب التعليقات")

            raise Exception(message)

        for item in data.get("items", []):

            snippet = item["snippet"]["topLevelComment"]["snippet"]

            comments.append({
                "comment": snippet.get("textDisplay", ""),
                "author": snippet.get("authorDisplayName", ""),
                "likes": snippet.get("likeCount", 0),
                "date": snippet.get("publishedAt", "")
            })

        next_token = data.get("nextPageToken")

        if not next_token:
            break

    return comments


# ---------------- جلب التعليقات بدون مفتاح ----------------

PIPED_HOSTS = [
    "https://api.piped.private.coffee",
    "https://pipedapi.adminforge.de",
    "https://pipedapi.kavin.rocks",
    "https://pipedapi.reallyaweso.me",
    "https://pipedapi.drgns.space",
]


def get_piped_comments(video_id, limit=20):

    last_error = ""

    for host in PIPED_HOSTS:

        try:

            response = requests.get(
                f"{host}/comments/{video_id}",
                timeout=15
            )

            if response.status_code != 200:
                last_error = f"{host}: HTTP {response.status_code}"
                continue

            data = response.json()

            if data.get("disabled"):
                raise Exception("التعليقات مغلقة على هذا الفيديو.")

            comments = []

            for item in data.get("comments") or []:

                text = (item.get("commentText") or "").strip()

                if not text:
                    continue

                comments.append({
                    "comment": text,
                    "author": item.get("author") or "",
                    "likes": item.get("likeCount") or 0,
                    "date": item.get("commentedTime") or ""
                })

                if len(comments) >= limit:
                    break

            if comments:
                return comments

            last_error = f"{host}: لا توجد تعليقات"

        except Exception as error:

            if "التعليقات مغلقة" in str(error):
                raise

            last_error = str(error)

    raise Exception(
        "تعذر جلب التعليقات من المصدر العام الآن "
        f"({last_error}). أعد المحاولة بعد قليل، "
        "أو أضف مفتاح YouTube Data API في الشريط الجانبي."
    )


# ---------------- الاتصال بـ Gemini ----------------

def gemini_request(prompt, api_key):

    url = (
        "https://generativelanguage.googleapis.com/"
        "v1beta/models/gemini-3.5-flash-lite:generateContent"
    )

    response = requests.post(
        url,
        params={"key": api_key},
        json={
            "contents": [{
                "parts": [{"text": prompt}]
            }],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.2
            }
        },
        timeout=120
    )

    try:
        data = response.json()
    except ValueError:
        raise Exception("تعذر قراءة استجابة Gemini")

    if response.status_code != 200:
        message = data.get(
            "error", {}
        ).get("message", "خطأ في Gemini API")

        lowered = message.lower()

        if "api key" in lowered or "api_key" in lowered:
            raise Exception(
                "مفتاح Gemini غير صحيح أو غير مفعّل. "
                "تحقق منه في الشريط الجانبي."
            )

        if response.status_code == 429 or "quota" in lowered:
            raise Exception(
                "انتهت حصة Gemini مؤقتًا. انتظر قليلًا ثم أعد المحاولة."
            )

        raise Exception(message)

    try:
        result = data["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(result)

    except (KeyError, IndexError, TypeError, json.JSONDecodeError):
        raise Exception("أعاد Gemini نتيجة غير صالحة بصيغة JSON")


# ---------------- تحليل التعليقات ----------------

def analyze_batch(comments, api_key):

    numbered = [
        {"id": i + 1, "text": item["comment"]}
        for i, item in enumerate(comments)
    ]

    prompt = f"""
أنت خبير في تحليل مشاعر تعليقات يوتيوب باللغة العربية.

حلل كل تعليق بشكل مستقل.

صنف المشاعر إلى واحدة من:
positive
negative
neutral

حدد أيضا:
- سبب التصنيف باختصار باللغة العربية.
- الموضوع الرئيسي للتعليق.
- هل يحتوي على إساءة أو شتائم أو تنمر واضح؟ true أو false.

قواعد مهمة:
1. لا تغير ترتيب المعرفات.
2. لا تخترع تعليقات.
3. لا تعتبر الاختلاف في الرأي إساءة.
4. التعليق غير الواضح يصنف neutral.
5. أعد جميع المعرفات دون حذف.

أعد JSON فقط بهذا الشكل:

{{
  "comments": [
    {{
      "id": 1,
      "sentiment": "positive",
      "reason": "تعليق إيجابي",
      "topic": "جودة المحتوى",
      "is_toxic": false
    }}
  ]
}}

التعليقات:
{json.dumps(numbered, ensure_ascii=False)}
"""

    result = gemini_request(prompt, api_key)

    if not isinstance(result, dict):
        raise Exception("أعاد Gemini نتيجة بصيغة غير متوقعة")

    comments_out = result.get("comments", [])

    return comments_out if isinstance(comments_out, list) else []


# ---------------- تحليل شامل للجمهور ----------------

def generate_insights(results, api_key):

    sample = [
        {
            "sentiment": x["sentiment"],
            "topic": x["topic"],
            "comment": x["comment"]
        }
        for x in results[:100]
    ]

    prompt = f"""
أنت محلل محترف لآراء جمهور يوتيوب.

اعتمادا على البيانات التالية فقط،
اكتب تقريرا باللغة العربية.

استخرج:
1. ملخص آراء الجمهور.
2. أهم نقاط القوة.
3. أبرز الانتقادات.
4. المواضيع الأكثر اهتماما.
5. اقتراحات لتحسين الفيديوهات القادمة.

لا تخترع معلومات.

أعد JSON بهذا الشكل:

{{
  "summary": "ملخص الجمهور",
  "strengths": ["نقطة قوة"],
  "criticisms": ["انتقاد"],
  "topics": ["موضوع"],
  "suggestions": ["اقتراح"]
}}

البيانات:
{json.dumps(sample, ensure_ascii=False)}
"""

    report = gemini_request(prompt, api_key)

    if not isinstance(report, dict):
        raise Exception("أعاد Gemini تقريرًا بصيغة غير متوقعة")

    for key in ("strengths", "criticisms", "topics", "suggestions"):
        value = report.get(key)
        if isinstance(value, str):
            report[key] = [value] if value.strip() else []
        elif not isinstance(value, list):
            report[key] = []

    if not isinstance(report.get("summary"), str):
        report["summary"] = ""

    return report


# ---------------- واجهة التحليل ----------------

if st.button("🚀 ابدأ تحليل التعليقات", type="primary"):

    if not gemini_key or not video_url:
        st.warning("يرجى إدخال مفتاح Gemini ورابط الفيديو.")

    else:

        video_id = get_video_id(video_url)

        if not video_id:
            st.error("رابط YouTube غير صحيح.")

        else:

            try:

                with st.spinner("جاري جلب تعليقات الفيديو..."):

                    if youtube_key.strip():

                        comments = get_comments(
                            video_id,
                            youtube_key,
                            max_comments
                        )
                        source_note = "YouTube Data API"

                    else:

                        comments = get_piped_comments(
                            video_id,
                            min(20, max_comments)
                        )
                        source_note = "مصدر عام بدون مفتاح يوتيوب"

                if not comments:
                    st.warning("لا توجد تعليقات متاحة لهذا الفيديو.")

                else:

                    st.success(
                        f"تم جلب {len(comments)} تعليق بنجاح "
                        f"({source_note})."
                    )

                    results = []
                    batch_size = 30

                    total_batches = (
                        len(comments) + batch_size - 1
                    ) // batch_size

                    progress = st.progress(0)
                    status = st.empty()

                    for batch_number, start in enumerate(
                        range(0, len(comments), batch_size)
                    ):

                        batch = comments[start:start + batch_size]

                        status.write(
                            f"تحليل الدفعة {batch_number + 1} "
                            f"من {total_batches}..."
                        )

                        analyzed = analyze_batch(
                            batch,
                            gemini_key
                        )

                        indexed = {
                            item.get("id"): item
                            for item in analyzed
                            if isinstance(item, dict)
                        }

                        for i, original in enumerate(batch):

                            item = indexed.get(i + 1, {})

                            sentiment = item.get(
                                "sentiment", "neutral"
                            )

                            if sentiment not in [
                                "positive", "negative", "neutral"
                            ]:
                                sentiment = "neutral"

                            results.append({
                                "comment": original["comment"],
                                "author": original["author"],
                                "likes": original["likes"],
                                "date": original["date"],
                                "sentiment": sentiment,
                                "reason": item.get("reason", ""),
                                "topic": item.get("topic", "غير محدد"),
                                "is_toxic": item.get("is_toxic", False)
                            })

                        progress.progress(
                            (batch_number + 1) / total_batches
                        )

                    status.success("اكتمل تحليل التعليقات!")

                    with st.spinner("إعداد التقرير الذكي..."):

                        insights = generate_insights(
                            results,
                            gemini_key
                        )

                    # حفظ النتائج داخل الجلسة

                    st.session_state["results"] = results
                    st.session_state["insights"] = insights

            except Exception as error:

                st.error(f"حدث خطأ: {error}")


# ---------------- عرض النتائج ----------------

if "results" in st.session_state:

    results = st.session_state["results"]
    insights = st.session_state["insights"]

    st.divider()
    st.header("📊 إحصائيات الجمهور")

    df = pd.DataFrame(results)

    counts = df["sentiment"].value_counts()

    positive = int(counts.get("positive", 0))
    negative = int(counts.get("negative", 0))
    neutral = int(counts.get("neutral", 0))
    total = len(df)

    c1, c2, c3, c4 = st.columns(4)

    c1.metric("إجمالي التعليقات", total)

    c2.metric(
        "😊 إيجابية",
        f"{positive} ({positive / total * 100:.1f}%)"
    )

    c3.metric(
        "😡 سلبية",
        f"{negative} ({negative / total * 100:.1f}%)"
    )

    c4.metric(
        "😐 محايدة",
        f"{neutral} ({neutral / total * 100:.1f}%)"
    )

    st.subheader("📈 توزيع المشاعر")

    chart_data = pd.DataFrame({
        "نوع التعليق": ["إيجابي", "سلبي", "محايد"],
        "العدد": [positive, negative, neutral]
    }).set_index("نوع التعليق")

    st.bar_chart(chart_data)

    # ---------------- التقرير الذكي ----------------

    st.divider()
    st.header("🧠 التقرير الذكي")

    st.subheader("ملخص آراء الجمهور")
    st.write(insights.get("summary", ""))

    col1, col2 = st.columns(2)

    with col1:
        st.subheader("💚 نقاط القوة")

        for item in insights.get("strengths", []):
            st.write("✅", item)

    with col2:
        st.subheader("⚠️ الانتقادات")

        for item in insights.get("criticisms", []):
            st.write("🔸", item)

    st.subheader("🔥 المواضيع المتكررة")

    for item in insights.get("topics", []):
        st.write("•", item)

    st.subheader("💡 اقتراحات الفيديوهات القادمة")

    for item in insights.get("suggestions", []):
        st.write("💡", item)

    # ---------------- الكلمات المتكررة ----------------

    st.divider()
    st.header("🔤 أكثر المواضيع تكرارا")

    topic_counts = Counter(
        str(x["topic"])
        for x in results
        if x["topic"] and x["topic"] != "غير محدد"
    )

    if topic_counts:
        st.bar_chart(
            pd.DataFrame(
                topic_counts.most_common(10),
                columns=["الموضوع", "عدد التكرارات"]
            ).set_index("الموضوع")
        )

    # ---------------- التعليقات المسيئة ----------------

    toxic_comments = [
        x for x in results if x["is_toxic"] is True
    ]

    st.divider()
    st.header("🚨 التعليقات المسيئة")

    st.metric("عدد التعليقات التي تحتاج مراجعة", len(toxic_comments))

    for item in toxic_comments:
        with st.expander(item["comment"][:100]):
            st.write(item["comment"])
            st.caption("تصنيف آلي، ويحتاج مراجعة بشرية.")

    # ---------------- جدول التعليقات ----------------

    st.divider()
    st.header("💬 تحليل كل تعليق")

    sentiment_filter = st.selectbox(
        "تصفية التعليقات",
        ["الكل", "إيجابية", "سلبية", "محايدة"]
    )

    sentiment_map = {
        "إيجابية": "positive",
        "سلبية": "negative",
        "محايدة": "neutral"
    }

    filtered = results

    if sentiment_filter != "الكل":
        filtered = [
            x for x in results
            if x["sentiment"] == sentiment_map[sentiment_filter]
        ]

    for item in filtered:

        emoji = {
            "positive": "😊",
            "negative": "😡",
            "neutral": "😐"
        }[item["sentiment"]]

        with st.expander(
            f"{emoji} {item['author']} — {item['likes']} إعجاب"
        ):

            st.write(item["comment"])
            st.caption("سبب التصنيف: " + item["reason"])
            st.caption("الموضوع: " + item["topic"])

    # ---------------- تحميل CSV ----------------

    st.divider()
    st.header("📥 تحميل النتائج")

    export_df = pd.DataFrame(results)

    export_df["sentiment"] = export_df["sentiment"].map({
        "positive": "إيجابي",
        "negative": "سلبي",
        "neutral": "محايد"
    })

    csv_data = export_df.to_csv(
        index=False,
        encoding="utf-8-sig"
    )

    st.download_button(
        "⬇️ تحميل تقرير CSV",
        data=csv_data,
        file_name="youtube_comments_analysis.csv",
        mime="text/csv"
    )

st.divider()

st.caption(
    "محلل تعليقات YouTube الذكي | Python + Streamlit + Gemini AI"
    )
