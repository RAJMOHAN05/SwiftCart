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


class LiveSupportChatTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user("agent", password="StrongPass123", is_staff=True)

    def test_agent_reply_reaches_customer_and_bot_steps_back(self):
        self.client.post(reverse("support:chat_api"), {"message": "Need help with a return"})
        conversation = Conversation.objects.get()

        customer = self.client
        staff = self.client_class()
        staff.force_login(self.staff)

        api = staff.get(reverse("support:inbox_api") + f"?conversation={conversation.id}").json()
        self.assertTrue(api["conversations"][0]["awaiting_reply"])
        self.assertEqual(api["active"]["messages"][0]["sender"], "customer")

        reply = staff.post(
            reverse("support:agent_reply", args=[conversation.id]),
            {"message": "Hi, I can help. What's your order number?"},
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.json()["messages"][-1]["sender"], "agent")
        self.assertFalse(staff.get(reverse("support:inbox_api")).json()["conversations"][0]["awaiting_reply"])

        # The customer's chat window shows the agent reply...
        messages = customer.get(reverse("support:chat_api")).json()["messages"]
        self.assertEqual(messages[-1]["sender"], "agent")

        # ...and once a human has joined, the bot no longer answers.
        messages = customer.post(reverse("support:chat_api"), {"message": "Order 42"}).json()["messages"]
        self.assertEqual([m["sender"] for m in messages][-2:], ["agent", "customer"])

    def test_empty_json_reply_is_rejected(self):
        conversation = Conversation.objects.create(session_key="abc")
        self.client.force_login(self.staff)
        response = self.client.post(
            reverse("support:agent_reply", args=[conversation.id]),
            {"message": "  "},
            HTTP_ACCEPT="application/json",
        )
        self.assertEqual(response.status_code, 400)

    def test_inbox_api_is_staff_only(self):
        response = self.client.get(reverse("support:inbox_api"))
        self.assertEqual(response.status_code, 302)

    def test_opening_chat_does_not_create_a_conversation(self):
        response = self.client.get(reverse("support:chat_api"))
        self.assertEqual(response.json()["messages"], [])
        self.assertEqual(Conversation.objects.count(), 0)

        self.client.post(reverse("support:chat_api"), {"message": "Hello"})
        self.assertEqual(Conversation.objects.count(), 1)
