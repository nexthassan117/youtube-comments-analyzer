
import os
from flask import Flask, request, render_template_string
from google import genai

app = Flask(__name__)

HTML = """
<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>محلل تعليقات يوتيوب</title>
<style>
body{font-family:Arial;background:#101827;color:white;padding:20px}
.box{max-width:650px;margin:auto;background:#1e293b;padding:20px;border-radius:15px}
h2{text-align:center;color:#38bdf8}
textarea{width:100%;height:190px;box-sizing:border-box;padding:12px;border-radius:10px;font-size:16px}
button{width:100%;padding:15px;background:#0284c7;color:white;border:0;border-radius:10px;font-size:18px;margin-top:12px}
.result{white-space:pre-wrap;background:#334155;padding:15px;border-radius:10px;margin-top:20px;line-height:1.8}
</style>
</head>
<body>
<div class="box">
<h2>محلل تعليقات يوتيوب</h2>
<p>الصق تعليقات الفيديو هنا:</p>
<form method="POST">
<textarea name="comments" required placeholder="الصق التعليقات هنا..."></textarea>
<button type="submit">حلّل التعليقات الآن</button>
</form>
{% if result %}
<div class="result">{{ result }}</div>
{% endif %}
</div>
</body>
</html>
"""

@app.route("/", methods=["GET", "POST"])
def home():
    result = ""
    if request.method == "POST":
        comments = request.form.get("comments", "").strip()
        key = os.environ.get("GEMINI_API_KEY")

        if not key:
            result = "يرجى إعداد مفتاح Gemini في إعدادات الموقع."
        elif not comments:
            result = "يرجى إدخال التعليقات أولاً."
        else:
            try:
                client = genai.Client(api_key=key)
                response = client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=f"""
حلل تعليقات يوتيوب التالية باللغة العربية.
استخرج:
1. آراء الجمهور.
2. الأسئلة المتكررة.
3. الانتقادات والمشاكل.
4. اقتراحات الجمهور.
5. خمسة أفكار فيديوهات جديدة.
6. عناوين جذابة للفيديو.
7. منشور فيسبوك مع هاشتاغات.

التعليقات:
{comments}
"""
                )
                result = response.text or "لم يتم الحصول على نتيجة."
            except Exception as e:
                result = "حدث خطأ أثناء التحليل: " + str(e)

    return render_template_string(HTML, result=result)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 10000)))
