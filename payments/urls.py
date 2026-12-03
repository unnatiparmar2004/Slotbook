from django.urls import path

from payments.views import CreatePaymentOrderView, RazorpayWebhookView

app_name = "payments"

urlpatterns = [
    path("create-order/", CreatePaymentOrderView.as_view(), name="create-order"),
    path("webhook/", RazorpayWebhookView.as_view(), name="webhook"),
]
