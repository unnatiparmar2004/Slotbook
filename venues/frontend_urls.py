from django.urls import path

from venues.frontend_views import (
    checkout_page,
    dashboard_page,
    index_view,
    login_view,
    my_bookings_page,
    payment_history_page,
    receipt_page,
    register_view,
    venue_detail_page,
)

urlpatterns = [
    path("", index_view, name="home"),
    path("login/", login_view, name="login-page"),
    path("register/", register_view, name="register-page"),
    path("venues/<int:pk>/", venue_detail_page, name="venue-detail-page"),
    path("checkout/<int:booking_id>/", checkout_page, name="checkout-page"),
    path("my-bookings/", my_bookings_page, name="my-bookings-page"),
    path("payment-history/", payment_history_page, name="payment-history-page"),
    path("receipt/<int:booking_id>/", receipt_page, name="receipt-page"),
    path("dashboard/", dashboard_page, name="dashboard-page"),
]
