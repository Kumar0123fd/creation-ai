from django.urls import path
from . import views

urlpatterns = [
    path("", views.home_page, name="home"),
    path("auth/", views.auth_page, name="auth"),
    path("quiz/", views.quiz_page, name="quiz"),
    path("pdf-maker/", views.pdf_maker_page, name="pdf_maker"),

    # Chat & History APIs
    path("api/chat/", views.chat_api, name="chat_api"),
    path("api/history/", views.history_api, name="history_api"),
    path("api/session/<int:session_id>/", views.session_detail_api, name="session_detail_api"),
    path("api/session/<int:session_id>/delete/", views.delete_session_api, name="delete_session_api"),

    # Quiz & PDF APIs
    path("api/quiz-generate/", views.quiz_generate_api, name="quiz_generate_api"),
    path("api/quiz-check/", views.quiz_check_api, name="quiz_check_api"),
    path("api/quiz-submit-all/", views.quiz_submit_all_api, name="quiz_submit_all_api"),
    path("api/quiz-stats/", views.quiz_stats_api, name="quiz_stats_api"),
    path("api/make-pdf/", views.make_pdf_api, name="make_pdf_api"),

    # Auth APIs
    path("api/signup/", views.signup_api, name="signup_api"),
    path("api/login/", views.login_api, name="login_api"),
    path("api/logout/", views.logout_api, name="logout_api"),
]