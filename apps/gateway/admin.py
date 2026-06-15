from django.contrib import admin
from .backends.fake import FakeSMSMessage


@admin.register(FakeSMSMessage)
class FakeSMSMessageAdmin(admin.ModelAdmin):
    list_display = ("recipient", "token", "template", "sent_at")
    search_fields = ("recipient", "token")
    readonly_fields = ("recipient", "token", "template", "sent_at", "lookup_params")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False