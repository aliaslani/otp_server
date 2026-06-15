from django.contrib import admin
from .models import OTPDevice, OTPLog


@admin.register(OTPDevice)
class OTPDeviceAdmin(admin.ModelAdmin):
    list_display = ("number", "purpose", "confirmed", "attempt_count", "is_expired_display", "updated_at")
    list_filter = ("purpose", "confirmed")
    search_fields = ("number",)
    readonly_fields = ("token_created_at", "confirmed_at", "created_at", "updated_at")

    @admin.display(boolean=True, description="Expired?")
    def is_expired_display(self, obj):
        return obj.is_expired


@admin.register(OTPLog)
class OTPLogAdmin(admin.ModelAdmin):
    list_display = ("number", "purpose", "event", "gateway", "ip_address", "created_at")
    list_filter = ("event", "purpose", "gateway")
    search_fields = ("number",)
    readonly_fields = ("created_at",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False