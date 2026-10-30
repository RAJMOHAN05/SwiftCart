from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import ChatMessage, Conversation


class SupportChatTests(TestCase):
    def test_anonymous_chat_creates_conversation_and_reply(self):
        response = self.client.post(
            reverse("support:chat_api"),
            {"message": "How can I track my order?"},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Conversation.objects.count(), 1)
        self.assertEqual(ChatMessage.objects.count(), 2)
        self.assertEqual(response.json()["messages"][-1]["sender"], "assistant")

    def test_staff_inbox_is_protected(self):
        response = self.client.get(reverse("support:inbox"))
        self.assertEqual(response.status_code, 302)
        staff = User.objects.create_user(
            username="agent",
            password="StrongPass123",
            is_staff=True,
        )
        self.client.force_login(staff)
        response = self.client.get(reverse("support:inbox"))
        self.assertEqual(response.status_code, 200)



class SupportFormattingTests(TestCase):
    def test_chat_times_use_local_time_and_inbox_reads_oldest_first(self):
        from datetime import datetime, timezone as dt_timezone
        from django.contrib.auth.models import User
        from django.urls import reverse
        from .models import ChatMessage, Conversation

        staff = User.objects.create_user("agent", password="StrongPass123", is_staff=True)
        conversation = Conversation.objects.create(session_key="abc")
        first = ChatMessage.objects.create(conversation=conversation, sender="customer", body="First message")
        second = ChatMessage.objects.create(conversation=conversation, sender="agent", body="Second message")
        ChatMessage.objects.filter(id=first.id).update(created_at=datetime(2026, 1, 1, 10, 0, tzinfo=dt_timezone.utc))
        ChatMessage.objects.filter(id=second.id).update(created_at=datetime(2026, 1, 1, 10, 5, tzinfo=dt_timezone.utc))

        self.client.force_login(staff)
        page = self.client.get(reverse("support:inbox") + f"?conversation={conversation.id}").content.decode()
        thread = page.split('class="sk-thread"', 1)[1]
        self.assertLess(thread.index("First message"), thread.index("Second message"))

        from .views import _serialize_messages
        times = [item["created_at"] for item in _serialize_messages(conversation)]
        self.assertEqual(times, ["03:30 PM", "03:35 PM"])  # 10:00 UTC is 3:30 PM in Asia/Kolkata
