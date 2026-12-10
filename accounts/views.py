import csv
from datetime import timedelta

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.db.models import Count, DecimalField, F, Sum
from django.db.models.functions import TruncDate
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render, resolve_url
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.http import url_has_allowed_host_and_scheme, urlencode
from django.views.decorators.http import require_POST

from orders.models import Order, OrderItem
from store.models import Product

from . import phone as phone_otp
from .forms import AddressForm, OTPForm, PhoneForm, RegisterForm, unique_username
from .models import Address, Profile

User = get_user_model()
AUTH_BACKEND = "accounts.backends.EmailOrPhoneBackend"


def register(request):
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")

    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user, backend=AUTH_BACKEND)
            messages.success(request, "Welcome to SwiftCart! Your account is ready.")
            return redirect("accounts:dashboard")
    else:
        form = RegisterForm()
    return render(request, "accounts/register.html", {"form": form})


# --- mobile number + OTP login ----------------------------------------------------------

def _safe_next(request, fallback="accounts:dashboard"):
    target = request.POST.get("next") or request.GET.get("next") or ""
    if target and url_has_allowed_host_and_scheme(
        target, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return target
    return resolve_url(fallback)


def _finish_phone_login(request, phone):
    """Log in (or sign up) the owner of a verified ``phone``, or link it to the current user.

    Returns ``(redirect_url, error)``.
    """
    owner = Profile.objects.filter(phone=phone).select_related("user").first()

    if request.user.is_authenticated:
        if owner and owner.user_id != request.user.id:
            return None, "This mobile number is already linked to another SwiftCart account."
        profile, _ = Profile.objects.get_or_create(user=request.user)
        profile.phone = phone
        profile.phone_verified_at = timezone.now()
        profile.save(update_fields=["phone", "phone_verified_at"])
        messages.success(request, f"Mobile number +91 {phone} is now linked. You can log in with it.")
        return _safe_next(request), None

    if owner:
        user = owner.user
        if not user.is_active:
            return None, "This account is disabled. Please contact support."
        Profile.objects.filter(pk=owner.pk).update(phone_verified_at=timezone.now())
        messages.success(request, "You are logged in.")
    else:
        with transaction.atomic():
            user = User(username=unique_username(f"+91{phone}"))
            user.set_unusable_password()
            user.save()
            Profile.objects.create(user=user, phone=phone, phone_verified_at=timezone.now())
        messages.success(request, "Welcome to SwiftCart! Your account is ready.")
    login(request, user, backend=AUTH_BACKEND)
    return _safe_next(request), None


def _phone_context(request, **extra):
    return {
        "otp_provider": phone_otp.provider(),
        "next": request.POST.get("next") or request.GET.get("next") or "",
        "linking": request.user.is_authenticated,
        **extra,
    }


def phone_login(request):
    """Step 1: ask for the mobile number and send the code."""
    provider = phone_otp.provider()
    if not provider:
        messages.info(request, "Mobile number login is not switched on yet. Please use email.")
        return redirect("login")

    form = PhoneForm(request.POST or None)
    if phone_otp.uses_server_codes() and request.method == "POST" and form.is_valid():
        ok, note = phone_otp.start_server_otp(request, form.cleaned_data["phone"])
        if ok:
            messages.info(request, note)
            url = reverse("accounts:phone_verify")
            nxt = request.POST.get("next")
            return redirect(f"{url}?{urlencode({'next': nxt})}" if nxt else url)
        form.add_error(None, note)
    return render(request, "accounts/phone_login.html", _phone_context(
        request,
        form=form,
        otp_form=OTPForm(),
        firebase_config={
            "apiKey": settings.FIREBASE_API_KEY,
            "authDomain": settings.FIREBASE_AUTH_DOMAIN,
            "projectId": settings.FIREBASE_PROJECT_ID,
        },
        firebase_js_version=settings.FIREBASE_JS_VERSION,
    ))


def phone_verify(request):
    """Step 2 for server-made codes (textbee or console): check the code the user typed."""
    if not phone_otp.uses_server_codes():
        return redirect("accounts:phone_login")
    phone = phone_otp.pending_phone(request)
    if not phone:
        messages.info(request, "Please enter your mobile number to get a code.")
        return redirect("accounts:phone_login")

    form = OTPForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        verified, error = phone_otp.check_console_otp(request, form.cleaned_data["code"])
        if verified:
            target, error = _finish_phone_login(request, verified)
            if target:
                return redirect(target)
            messages.error(request, error)
            return redirect("accounts:phone_login")
        if not phone_otp.pending_phone(request):
            messages.error(request, error)
            return redirect("accounts:phone_login")
        form.add_error("code", error)
    return render(request, "accounts/phone_verify.html", _phone_context(request, form=form, phone=phone))


@require_POST
def phone_firebase(request):
    """Step 2 for Firebase: the browser posts the ID token after Firebase checked the code."""
    if phone_otp.provider() != "firebase":
        return JsonResponse({"ok": False, "error": "Firebase login is not configured."}, status=400)
    try:
        phone = phone_otp.verify_firebase_token(request.POST.get("id_token", ""))
    except phone_otp.FirebaseTokenError as exc:
        return JsonResponse({"ok": False, "error": str(exc)}, status=400)
    target, error = _finish_phone_login(request, phone)
    if error:
        return JsonResponse({"ok": False, "error": error}, status=400)
    return JsonResponse({"ok": True, "redirect": target})


@login_required
def dashboard(request):
    return render(
        request,
        "accounts/dashboard.html",
        {
            "recent_orders": request.user.orders.prefetch_related("items")[:5],
            "wishlist_items": request.user.wishlist_items.select_related("product")[:4],
        },
    )


@login_required
def address_book(request):
    if request.method == "POST":
        form = AddressForm(request.POST)
        if form.is_valid():
            address = form.save(commit=False)
            address.user = request.user
            address.save()
            messages.success(request, "Address saved.")
            return redirect("accounts:addresses")
    else:
        form = AddressForm(initial={"full_name": request.user.get_full_name()})
    return render(
        request,
        "accounts/addresses.html",
        {"addresses": request.user.addresses.all(), "form": form},
    )


@login_required
def address_edit(request, address_id):
    address = get_object_or_404(Address, id=address_id, user=request.user)
    form = AddressForm(request.POST or None, instance=address)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Address updated.")
        return redirect("accounts:addresses")
    return render(request, "accounts/address_edit.html", {"form": form, "address": address})


@login_required
@require_POST
def address_delete(request, address_id):
    address = get_object_or_404(Address, id=address_id, user=request.user)
    address.delete()
    messages.info(request, "Address removed.")
    return redirect("accounts:addresses")


@login_required
@require_POST
def address_make_default(request, address_id):
    address = get_object_or_404(Address, id=address_id, user=request.user)
    address.is_default = True
    address.save()
    messages.success(request, f"{address.get_label_display()} address is now your default.")
    return redirect("accounts:addresses")


def _date_range(request, default_days=30):
    today = timezone.localdate()
    start = parse_date(request.GET.get("start", "")) or today - timedelta(days=default_days - 1)
    end = parse_date(request.GET.get("end", "")) or today
    if start > end:
        start, end = end, start
    if (end - start).days > 365:
        start = end - timedelta(days=365)
    return start, end


@staff_member_required
def seller_dashboard(request):
    start, end = _date_range(request)
    orders = Order.objects.filter(created_at__date__range=(start, end))
    completed = orders.exclude(status="cancelled")
    revenue = completed.aggregate(total=Sum("total"))["total"] or 0
    order_count = orders.count()
    average_order = completed.aggregate(total=Sum("total"))["total"] or 0
    average_order = average_order / completed.count() if completed.count() else 0

    period_days = (end - start).days + 1
    previous_start = start - timedelta(days=period_days)
    previous_end = start - timedelta(days=1)
    previous_revenue = (
        Order.objects.filter(created_at__date__range=(previous_start, previous_end))
        .exclude(status="cancelled")
        .aggregate(total=Sum("total"))["total"]
        or 0
    )
    if previous_revenue:
        revenue_growth = float((revenue - previous_revenue) * 100 / previous_revenue)
    else:
        revenue_growth = 100.0 if revenue else 0.0

    revenue_data = list(
        completed.annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(revenue=Sum("total"), orders=Count("id"))
        .order_by("day")
    )
    for row in revenue_data:
        row["day"] = row["day"].isoformat()

    category_sales = list(
        OrderItem.objects.filter(
            order__created_at__date__range=(start, end)
        )
        .exclude(order__status="cancelled")
        .values("product__category__name")
        .annotate(
            revenue=Sum(
                F("price") * F("quantity"),
                output_field=DecimalField(max_digits=14, decimal_places=2),
            )
        )
        .order_by("-revenue")[:8]
    )
    context = {
        "start": start,
        "end": end,
        "revenue": revenue,
        "revenue_growth": revenue_growth,
        "average_order": average_order,
        "orders_count": order_count,
        "customers_count": completed.values("user").distinct().count(),
        "products_count": Product.objects.count(),
        "low_stock": Product.objects.filter(stock__lte=5).order_by("stock")[:8],
        "recent_orders": orders.select_related("user").order_by("-created_at")[:8],
        "status_data": list(
            orders.values("status").annotate(total=Count("id")).order_by("status")
        ),
        "top_products": list(
            OrderItem.objects.filter(order__created_at__date__range=(start, end))
            .exclude(order__status="cancelled")
            .values("product__name")
            .annotate(quantity=Sum("quantity"))
            .order_by("-quantity")[:6]
        ),
        "revenue_data": revenue_data,
        "category_sales": category_sales,
    }
    return render(request, "accounts/seller_dashboard.html", context)


@staff_member_required
def sales_report(request):
    start, end = _date_range(request)
    orders = (
        Order.objects.filter(created_at__date__range=(start, end))
        .select_related("user")
        .prefetch_related("items")
        .order_by("-created_at")
    )
    revenue = orders.exclude(status="cancelled").aggregate(total=Sum("total"))["total"] or 0

    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = (
            f'attachment; filename="swiftcart-sales-{start}-{end}.csv"'
        )
        writer = csv.writer(response)
        writer.writerow(
            [
                "Order ID",
                "Date",
                "Customer",
                "Email",
                "Status",
                "Payment",
                "UTR / Transaction Reference",
                "Items",
                "Subtotal",
                "Discount",
                "Revenue",
                "Tracking ID",
            ]
        )
        for order in orders:
            writer.writerow(
                [
                    order.id,
                    timezone.localtime(order.created_at).strftime("%Y-%m-%d %H:%M"),
                    order.full_name,
                    order.email,
                    order.get_status_display(),
                    order.get_payment_method_display(),
                    order.transaction_reference,
                    sum(item.quantity for item in order.items.all()),
                    order.subtotal,
                    order.discount,
                    0 if order.status == "cancelled" else order.total,
                    order.tracking_number,
                ]
            )
        writer.writerow([])
        writer.writerow(["TOTAL REVENUE", "", "", "", "", "", "", "", "", "", f"{revenue:.2f}", ""])
        return response

    return render(
        request,
        "accounts/sales_report.html",
        {
            "orders": orders,
            "start": start,
            "end": end,
            "revenue": revenue,
            "orders_count": orders.count(),
            "delivered_count": orders.filter(status="delivered").count(),
            "cancelled_count": orders.filter(status="cancelled").count(),
        },
    )
