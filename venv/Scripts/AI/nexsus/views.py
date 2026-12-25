import html
import io
import json
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_http_methods, require_POST
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from .models import ChatMessage, ChatSession, QuizScore
from .services.gemini_service import build_contents, generate_study_response


def home_page(request):
    return render(request, "nexsus/index.html")


def auth_page(request):
    return render(request, "nexsus/auth.html")


def quiz_page(request):
    return render(request, "nexsus/quiz.html")


def pdf_maker_page(request):
    return render(request, "nexsus/pdf_maker.html")


def _session_queryset(request):
    if request.user.is_authenticated:
        return ChatSession.objects.filter(user=request.user).order_by("-id")
    return ChatSession.objects.filter(user__isnull=True).order_by("-id")


def _quiz_summary(request):
    qs = (
        QuizScore.objects.filter(user=request.user)
        if request.user.is_authenticated
        else QuizScore.objects.filter(user__isnull=True)
    )
    total = qs.count()
    right = qs.filter(is_right=True).count()
    return {"right_count": right, "total_count": total}


@require_POST
def quiz_generate_api(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid request data."}, status=400)

    topic = (data.get("topic") or "").strip()
    language = (data.get("language") or "English").strip() or "English"

    if not topic:
        return JsonResponse({"error": "Please type a topic first."}, status=400)

    prompt = (
        f"Create 10 different beginner multiple-choice questions on: {topic}\n"
        f"Language: {language}\n"
        "Use this exact format for every question:\n"
        "QUESTION: <question text>\n"
        "A) <option A>\n"
        "B) <option B>\n"
        "C) <option C>\n"
        "D) <option D>"
    )

    raw = generate_study_response([prompt])
    lines = raw.split("\n")

    questions = []
    current_question = None
    current_options = []

    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue

        if line.upper().startswith("QUESTION:"):
            # Save the previous complete question before starting a new one
            if current_question and len(current_options) == 4:
                questions.append({
                    "question": current_question,
                    "options": current_options,
                })
            current_question = line.split(":", 1)[1].strip()
            current_options = []

        elif line.upper().startswith(("A)", "B)", "C)", "D)")):
            if len(current_options) < 4:
                current_options.append(line)

    # Save the last question after the loop finishes
    if current_question and len(current_options) == 4:
        questions.append({
            "question": current_question,
            "options": current_options,
        })

    questions = questions[:10]

    if len(questions) == 0:
        return JsonResponse({
            "error": "Could not make questions for this topic. Please try again."
        }, status=500)

    return JsonResponse({
        "topic": topic,
        "total_questions": len(questions),
        "questions": questions,
    })


@require_POST
def chat_api(request):
    action = (request.POST.get("action") or "send").strip()
    user_sessions = (
        ChatSession.objects.filter(user=request.user).order_by("-id")
        if request.user.is_authenticated
        else ChatSession.objects.filter(user__isnull=True).order_by("-id")
    )

    # 1. LIST SAVED SESSIONS
    if action == "list":
        sessions = [{"id": s.id, "title": s.title} for s in user_sessions[:40]]
        return JsonResponse({"sessions": sessions})

    # 2. OPEN ONE SAVED SESSION
    if action == "open":
        session_id = request.POST.get("session_id")
        session = get_object_or_404(user_sessions, id=session_id)
        messages = [{"sender": m.sender, "text": m.text} for m in session.messages.order_by("id")]
        return JsonResponse({"session_id": session.id, "title": session.title, "messages": messages})

    # 3. DELETE A SAVED SESSION
    if action == "delete":
        session_id = request.POST.get("session_id")
        session = get_object_or_404(user_sessions, id=session_id)
        session.delete()
        return JsonResponse({"deleted": True, "session_id": session_id})

    # 4. SEND MESSAGE & GET AI REPLY (DEFAULT)
    prompt = (request.POST.get("prompt") or "").strip()
    language = (request.POST.get("language") or "English").strip() or "English"
    session_id = request.POST.get("session_id")

    if not prompt:
        return JsonResponse({"error": "Please enter a question."}, status=400)

    session = user_sessions.filter(id=session_id).first() if session_id else None
    if not session:
        session = ChatSession.objects.create(
            user=request.user if request.user.is_authenticated else None,
            title=prompt[:60],
        )

    ChatMessage.objects.create(session=session, sender="user", text=prompt)
    contents = build_contents(prompt=prompt, language=language, make_pdf=False)
    reply = generate_study_response(contents)
    ChatMessage.objects.create(session=session, sender="ai", text=reply)

    return JsonResponse({"session_id": session.id, "reply": reply})


def history_api(request):
    sessions = [
        {"id": s.id, "title": s.title}
        for s in _session_queryset(request)[:40]
    ]
    return JsonResponse({"sessions": sessions})


def session_detail_api(request, session_id):
    session = get_object_or_404(_session_queryset(request), id=session_id)
    messages = [
        {"sender": m.sender, "text": m.text}
        for m in session.messages.order_by("id")
    ]
    return JsonResponse({"session_id": session.id, "title": session.title, "messages": messages})


@require_http_methods(["DELETE", "POST"])
def delete_session_api(request, session_id):
    session = get_object_or_404(_session_queryset(request), id=session_id)
    session.delete()
    return JsonResponse({"deleted": True, "session_id": session_id})


@require_POST
def quiz_check_api(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid request data."}, status=400)

    question = (data.get("question") or "").strip()
    answer = (data.get("answer") or "").strip()
    subject = (data.get("subject") or "General").strip()[:120]
    language = (data.get("language") or "English").strip() or "English"

    if not question or not answer:
        return JsonResponse({"error": "Select an answer first."}, status=400)

    prompt = (
        f"Question:\n{question}\n\n"
        f"Student selected: {answer}\n\n"
        f"Start the first line with 'RESULT: RIGHT' or 'RESULT: WRONG'. "
        f"Then give a short explanation in 2-3 simple lines in {language}."
    )
    feedback = generate_study_response([prompt])
    first_line = feedback.splitlines()[0].upper() if feedback.splitlines() else ""
    is_right = "RESULT: RIGHT" in first_line

    QuizScore.objects.create(
        user=request.user if request.user.is_authenticated else None,
        subject=subject,
        is_right=is_right,
    )

    stats = _quiz_summary(request)
    return JsonResponse({
        "is_right": is_right,
        "feedback": feedback,
        "right_count": stats["right_count"],
        "total_count": stats["total_count"],
    })


@require_POST
def quiz_submit_all_api(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid request data."}, status=400)

    topic = (data.get("topic") or "General").strip()[:120]
    language = (data.get("language") or "English").strip() or "English"
    items = data.get("items") or []

    if not items:
        return JsonResponse({"error": "No quiz items to validate."}, status=400)

    correct_count = 0
    wrong_count = 0
    unanswered_count = 0
    details = []

    for idx, entry in enumerate(items, start=1):
        question = (entry.get("question") or "").strip()
        selected_answer = (entry.get("answer") or "").strip()

        if not selected_answer:
            unanswered_count = unanswered_count + 1
            QuizScore.objects.create(
                user=request.user if request.user.is_authenticated else None,
                subject=topic,
                is_right=False,
            )
            details.append({
                "number": idx,
                "question": question,
                "selected": "Not answered",
                "is_right": False,
                "feedback": "Not answered.",
            })
            continue

        prompt = (
            f"Question:\n{question}\n\n"
            f"Student selected: {selected_answer}\n\n"
            f"Start the first line with 'RESULT: RIGHT' or 'RESULT: WRONG'. "
            f"Then give a short explanation in 1-2 simple lines in {language}."
        )
        feedback = generate_study_response([prompt])
        first_line = feedback.splitlines()[0].upper() if feedback.splitlines() else ""
        is_right = "RESULT: RIGHT" in first_line

        if is_right:
            correct_count = correct_count + 1
        else:
            wrong_count = wrong_count + 1

        QuizScore.objects.create(
            user=request.user if request.user.is_authenticated else None,
            subject=topic,
            is_right=is_right,
        )

        details.append({
            "number": idx,
            "question": question,
            "selected": selected_answer,
            "is_right": is_right,
            "feedback": feedback,
        })

    stats = _quiz_summary(request)
    return JsonResponse({
        "correct_count": correct_count,
        "wrong_count": wrong_count,
        "unanswered_count": unanswered_count,
        "total_questions": len(items),
        "details": details,
        "right_count": stats["right_count"],
        "total_count": stats["total_count"],
    })


def quiz_stats_api(request):
    return JsonResponse(_quiz_summary(request))

@require_POST
def make_pdf_api(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid request data."}, status=400)

    topic = (data.get("topic") or "").strip()
    language = (data.get("language") or "English").strip() or "English"

    if not topic:
        return JsonResponse({"error": "Please enter a study topic."}, status=400)

    contents = build_contents(prompt=topic, language=language, make_pdf=True)
    notes_text = generate_study_response(contents)

    if not notes_text or notes_text.startswith(("GEMINI_API_KEY", "AI Error", "AI request could not complete")):
        return JsonResponse({"error": notes_text or "Could not generate study notes."}, status=500)

    safe_topic = html.escape(topic).encode("latin-1", "ignore").decode("latin-1") or "Study Topic"

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    styles = getSampleStyleSheet()
    story = [
        Paragraph(f"<b>Nexsus Study Notes: {safe_topic}</b>", styles["Title"]),
        Spacer(1, 12),
    ]

    for line in notes_text.splitlines():
        clean = line.strip().replace("**", "")
        safe_line = html.escape(clean).encode("latin-1", "ignore").decode("latin-1")
        if safe_line:
            story.append(Paragraph(safe_line, styles["BodyText"]))
            story.append(Spacer(1, 6))

    doc.build(story)
    buffer.seek(0)

    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="nexsus_study_notes.pdf"'
    return response

def make_pdf(request):
    if request.method == "POST":
        print("CONTENT TYPE:", request.content_type)
        print("POST DATA:", request.POST)
        print("FILES:", request.FILES)
        print("RAW BODY:", request.body[:200])
        ...

@require_POST
def signup_api(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON."}, status=400)

    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    confirm_password = data.get("confirm_password") or ""

    if len(username) < 3:
        return JsonResponse({"error": "Username must be at least 3 characters."}, status=400)
    if len(password) < 8:
        return JsonResponse({"error": "Password must be at least 8 characters."}, status=400)
    if password != confirm_password:
        return JsonResponse({"error": "Passwords do not match."}, status=400)
    if User.objects.filter(username=username).exists():
        return JsonResponse({"error": "Username already taken."}, status=400)

    user = User.objects.create_user(username=username, password=password)
    login(request, user)
    return JsonResponse({"ok": True, "redirect_url": "/"})


@require_POST
def login_api(request):
    try:
        data = json.loads(request.body)
    except json.JSONDecodeError:
        return JsonResponse({"error": "Invalid JSON."}, status=400)

    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    user = authenticate(request, username=username, password=password)
    if not user:
        return JsonResponse({"error": "Wrong username or password."}, status=400)

    login(request, user)
    return JsonResponse({"ok": True, "redirect_url": "/"})


@require_POST
def logout_api(request):
    logout(request)
    return JsonResponse({"ok": True, "redirect_url": "/auth/"})