from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from .models import ChatMessage, Conversation


class ChatMessageInline(admin.TabularInline):
    model = ChatMessage
    extra = 0
    readonly_fields = ["sender", "user", "body", "created_at"]


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ["id", "user", "subject", "status", "updated_at", "live_chat"]
    list_filter = ["status", "updated_at"]
    search_fields = ["user__username", "subject", "messages__body"]
    readonly_fields = ["live_chat"]
    inlines = [ChatMessageInline]

    @admin.display(description="Live chat")
    def live_chat(self, obj):
        if not obj.pk:
            return "-"
        url = reverse("support:inbox") + f"?conversation={obj.pk}"
        return format_html('<a class="button" href="{}">Reply in live chat</a>', url)


@admin.register(ChatMessage)
class ChatMessageAdmin(admin.ModelAdmin):
    list_display = ["conversation", "sender", "user", "created_at"]
    list_filter = ["sender", "created_at"]
    search_fields = ["body", "user__username"]

