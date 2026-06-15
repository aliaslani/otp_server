from django.urls import path
from .views import SendOTPView, VerifyOTPView, OTPLogListView

urlpatterns = [
    path("send/", SendOTPView.as_view(), name="otp-send"),
    path("verify/", VerifyOTPView.as_view(), name="otp-verify"),
    path("logs/", OTPLogListView.as_view(), name="otp-logs"),
]