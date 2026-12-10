from django.urls import path

from payments.views import (
    BookingReceiptDownloadView,
    BookingReceiptView,
    CreatePaymentOrderView,
    MockPaymentInitiateView,
    MockPaymentProcessView,
    PaymentHistoryView,
    RazorpayWebhookView,
)

app_name = "payments"

urlpatterns = [
    path("create-order/", CreatePaymentOrderView.as_view(), name="create-order"),
    path("webhook/", RazorpayWebhookView.as_view(), name="webhook"),
    path("mock/initiate/", MockPaymentInitiateView.as_view(), name="mock-initiate"),
    path("mock/process/", MockPaymentProcessView.as_view(), name="mock-process"),
    path("history/", PaymentHistoryView.as_view(), name="payment-history"),
    path("receipt/<int:booking_id>/", BookingReceiptView.as_view(), name="booking-receipt"),
    path("receipt/<int:booking_id>/download/", BookingReceiptDownloadView.as_view(), name="booking-receipt-download"),
]
