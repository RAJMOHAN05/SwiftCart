from django.conf import settings
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from store.models import Product
from .cart import Cart
from .forms import CartAddProductForm, CouponApplyForm
from .models import Coupon

@require_POST
def cart_add(request, product_id):
    cart = Cart(request)
    product = get_object_or_404(Product, id=product_id, available=True)
    form = CartAddProductForm(request.POST)
    # Product cards and the product page add in the background and stay on the page.
    is_ajax = request.headers.get("x-requested-with") == "XMLHttpRequest"
    added = False
    if not form.is_valid():
        message = "Choose a quantity between 1 and 10."
    else:
        quantity = form.cleaned_data["quantity"]
        in_cart = cart.cart.get(str(product.id), {}).get("quantity", 0)
        new_quantity = quantity if form.cleaned_data["override"] else in_cart + quantity
        if new_quantity > product.stock:
            message = f"Only {product.stock} units are available."
        else:
            cart.add(
                product=product,
                quantity=quantity,
                override_quantity=form.cleaned_data["override"],
            )
            added = True
            message = f"{product.name} added to cart."

    if is_ajax:
        return JsonResponse(
            {"added": added, "message": message, "count": len(cart)},
            status=200 if added else 400,
        )
    if added:
        messages.success(request, message)
    elif form.is_valid():
        messages.error(request, message)
    return redirect("cart:cart_detail")

@require_POST
def cart_remove(request, product_id):
    cart = Cart(request)
    product = get_object_or_404(Product, id=product_id)
    cart.remove(product)
    messages.info(request, f"{product.name} removed from cart.")
    return redirect("cart:cart_detail")

def cart_detail(request):
    return render(
        request,
        "cart/detail.html",
        {"cart": Cart(request), "coupon_form": CouponApplyForm()},
    )

@require_POST
def coupon_apply(request):
    now = timezone.now()
    form = CouponApplyForm(request.POST)
    request.session[settings.CART_COUPON_ID] = None
    if form.is_valid():
        code = form.cleaned_data["code"].strip()
        coupon = Coupon.objects.filter(
            code__iexact=code,
            valid_from__lte=now,
            valid_to__gte=now,
            active=True,
        ).first()
        if coupon and not coupon.is_available_to(request.user):
            messages.error(request, f"{coupon.code} is only for your first order.")
        elif coupon:
            request.session[settings.CART_COUPON_ID] = coupon.id
            messages.success(request, f"Coupon {coupon.code} applied.")
        else:
            messages.error(request, "This coupon is invalid or expired.")
    return redirect("cart:cart_detail")
