# app.py
from flask import Flask, request, render_template_string
import re
from google import genai
import random
import json
import os
from dotenv import load_dotenv

load_dotenv()

api_key = os.getenv("API_KEY")

app = Flask(__name__)

# ====== HTML TEMPLATE ======
HTML_TEMPLATE = """
<!doctype html>
<html>
<head>
<title>AI Q&A Generator</title>
<style>
body { font-family: Arial, sans-serif; margin: 40px; }
textarea { width: 400px; }
input, select { margin-bottom: 10px; }
.card { background: #f0f0f0; padding: 15px; margin: 10px 0; border-radius: 8px; }
.error { color: red; font-weight: bold; }
</style>
</head>
<body>
<h2>AI Question & Answer Generator (Gemini)</h2>
<form method="post">
  Topic: <input type="text" name="topic" required value="{{ request.form.get('topic','') }}" style="width:600px;"><br>
  
  Difficulty:
  <select name="difficulty">
    <option value="easy" {% if request.form.get('difficulty')=='easy' %}selected{% endif %}>Easy</option>
    <option value="moderate" {% if request.form.get('difficulty')=='moderate' %}selected{% endif %}>Moderate</option>
    <option value="hard" {% if request.form.get('difficulty')=='hard' %}selected{% endif %}>Hard</option>
    <option value="random" {% if request.form.get('difficulty')=='random' %}selected{% endif %}>Random</option>
  </select><br>
  
  Number of Questions (default 3): 
  <input type="number" name="num_questions" min="1" value="{{ request.form.get('num_questions','3') }}"><br>
  
  Additional Instructions (optional):<br>
  <textarea name="instructions" rows="3" cols="50">{{ request.form.get('instructions','') }}</textarea><br>
  
  <input type="submit" value="Generate Q&A">
</form>

{% if error %}
<div class="error">{{ error }}</div>
{% endif %}

{% if qna_pairs %}
<h3>Generated Q&A Pairs:</h3>
{% for q,a in qna_pairs %}
<div class="card">
<b>Q:</b> {{ q }}<br>
<b>A:</b> {{ a }}
</div>
{% endfor %}
{% endif %}
</body>
</html>
"""

# Initialize Client
client = genai.Client(api_key=api_key)

# ====== Generate Q&A FUNCTION ======
def generate_qna(topic, difficulty="easy", instructions="", num_questions=3):
    if difficulty == "random":
        difficulty = random.choice(["easy", "moderate", "hard"])

    # Prompt asking the model to return JSON for easier parsing
    prompt = f"""
Generate {num_questions} {difficulty} question and answer pairs on the topic '{topic}'.
Return the output strictly as a JSON array of objects, where each object has 'question' and 'answer' keys.
Example format:
[
  {{"question": "Q1 text", "answer": "A1 text"}},
  {{"question": "Q2 text", "answer": "A2 text"}}
]
Do not include any text outside the JSON array.
"""
    if instructions:
        prompt += f"\nAdditional instructions: {instructions}"

    try:
        # Call the Gemini model
        response = client.models.generate_content(
            model="gemini-2.0-flash",
            contents=prompt
        )

        # The model's text output
        text = response.text

        # Print the raw response to console
        print("=== Raw Model Response ===")
        print(text)
        print("==========================")

        # Strip any triple-quote or markdown fences wrapping the JSON
        text = text.strip()
        if text.startswith("'''json[") and text.endswith("]'''"):
            text = text[len("'''json"):-3].strip()
        elif text.startswith("```json") and text.endswith("```"):
            text = "\n".join(text.splitlines()[1:-1]).strip()
        elif text.startswith("```") and text.endswith("```"):
            text = "\n".join(text.splitlines()[1:-1]).strip()

        # Parse JSON
        try:
            qna_pairs = json.loads(text)
            return [(item['question'], item['answer']) for item in qna_pairs], None
        except json.JSONDecodeError:
            # Fallback: return raw text if JSON parsing fails
            return text, None

    except Exception as e:
        return "", str(e)


# ====== Parse raw text into Q&A pairs ======
def parse_qna(text):
    pairs = []
    try:
        data = json.loads(text)
        for item in data:
            q = item.get("question", "").strip()
            a = item.get("answer", "").strip()
            if q and a:
                pairs.append((q, a))
    except json.JSONDecodeError:
        # fallback to old text parsing if not JSON
        lines = text.splitlines()
        q, a = None, None
        for line in lines:
            line = line.strip()
            if re.match(r"^(?:Q\d*|Question|\d+)[).:-]\s*", line, re.I):
                q = re.sub(r"^(?:Q\d*|Question|\d+)[).:-]\s*", "", line, flags=re.I).strip()
            elif re.match(r"^(?:A\d*|Answer)[).:-]\s*", line, re.I):
                a = re.sub(r"^(?:A\d*|Answer)[).:-]\s*", "", line, flags=re.I).strip()
            if q and a:
                pairs.append((q, a))
                q, a = None, None
    return pairs

# ====== Flask route ======
@app.route("/", methods=["GET", "POST"])
def home():
    qna_pairs = None
    error = None
    if request.method == "POST":
        topic = request.form.get("topic")
        difficulty = request.form.get("difficulty", "easy")
        num_questions = request.form.get("num_questions") or 3
        instructions = request.form.get("instructions", "")
        try:
            num_questions = int(num_questions)
        except ValueError:
            num_questions = 3

        result, error = generate_qna(topic, difficulty, instructions, num_questions)
        if result:
            # If result is a list (parsed JSON), use it directly
            if isinstance(result, list):
                qna_pairs = result
            else:
                # Otherwise, try to parse the raw text
                qna_pairs = parse_qna(result)

    return render_template_string(HTML_TEMPLATE, qna_pairs=qna_pairs, error=error)


# ====== Run Flask ======
if __name__ == "__main__":
    app.run(debug=True)
