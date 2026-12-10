from django.urls import path
from . import views

app_name = "accounts"

urlpatterns = [
    path("seller/", views.seller_dashboard, name="seller_dashboard"),
    path("seller/reports/", views.sales_report, name="sales_report"),
    path("register/", views.register, name="register"),
    path("phone/", views.phone_login, name="phone_login"),
    path("phone/verify/", views.phone_verify, name="phone_verify"),
    path("phone/firebase/", views.phone_firebase, name="phone_firebase"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("addresses/", views.address_book, name="addresses"),
    path("addresses/<int:address_id>/edit/", views.address_edit, name="address_edit"),
    path("addresses/<int:address_id>/delete/", views.address_delete, name="address_delete"),
    path("addresses/<int:address_id>/default/", views.address_make_default, name="address_default"),
]
