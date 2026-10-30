from django.urls import path
from . import views

app_name = "accounts"

urlpatterns = [
    path("seller/", views.seller_dashboard, name="seller_dashboard"),
    path("seller/reports/", views.sales_report, name="sales_report"),
    path("register/", views.register, name="register"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("addresses/", views.address_book, name="addresses"),
    path("addresses/<int:address_id>/edit/", views.address_edit, name="address_edit"),
    path("addresses/<int:address_id>/delete/", views.address_delete, name="address_delete"),
    path("addresses/<int:address_id>/default/", views.address_make_default, name="address_default"),
]
