import time
from django.conf import settings
from google import genai
from google.genai import types
from google.genai.errors import APIError

SYSTEM_INSTRUCTION = (
    "You are a helpful AI Student Study Partner for beginners. "
    "Give clear, short, easy-to-understand answers using simple points. "
    "Reply in the requested language."
)

PRIMARY_MODEL = "gemini-3.5-flash-lite"
FALLBACK_MODEL = "gemini-3.8-flash"


def get_gemini_client():
    api_key = getattr(settings, "GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    return genai.Client(api_key=api_key)


def build_contents(prompt, language="English", make_pdf=False):
    text = (prompt or "").strip()
    if make_pdf:
        return [
            f"Create clean study notes with short headings and bullet points for: {text}\n"
            f"Language: {language}."
        ]
    return [f"{text}\nLanguage: {language}."]


def generate_study_response(contents):
    client = get_gemini_client()
    if not client:
        return "GEMINI_API_KEY is missing. Add it to .env and restart the server."

    last_reason = "Unknown error"

    for model_name, max_retries in ((PRIMARY_MODEL, 1), (FALLBACK_MODEL, 0)):
        for attempt in range(max_retries + 1):
            try:
                res = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        system_instruction=SYSTEM_INSTRUCTION,
                        temperature=0.4,
                        max_output_tokens=800,
                    ),
                )
                if res.text:
                    return res.text
                last_reason = f"{model_name} returned an empty response."
            except APIError as e:
                code = getattr(e, "code", None)
                last_reason = f"{model_name} -> {code}: {getattr(e, 'message', str(e))}"
                if code in (503, 429) and attempt < max_retries:
                    time.sleep(0.3)
                    continue
                if code in (503, 429, 404):
                    break
                return f"AI Error ({code}): {getattr(e, 'message', str(e))}"
            except Exception as e:
                last_reason = f"{model_name} -> {type(e).__name__}: {str(e)}"
                break

    return f"AI request could not complete ({last_reason}). Please try again."