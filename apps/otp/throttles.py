from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class OTPSendAnonThrottle(AnonRateThrottle):
    scope = "otp_send"


class OTPSendUserThrottle(UserRateThrottle):
    scope = "otp_send"


class OTPVerifyAnonThrottle(AnonRateThrottle):
    scope = "otp_verify"


class OTPVerifyUserThrottle(UserRateThrottle):
    scope = "otp_verify"