import json
import logging

from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_exempt
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema, inline_serializer
from rest_framework import permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsCustomer
from payments.services import (
    create_payment_order,
    process_razorpay_webhook,
    verify_razorpay_signature,
)

logger = logging.getLogger(__name__)


class CreatePaymentOrderView(APIView):
    """
    Initiate a Razorpay order for an active PENDING booking.
    """
    permission_classes = [permissions.IsAuthenticated, IsCustomer]

    @extend_schema(
        summary="Create Razorpay payment order",
        description="Generates an order id for a PENDING booking before it expires. Returns order details for checkout.",
        request=inline_serializer(
            name="CreateOrderRequest",
            fields={"booking_id": serializers.IntegerField()},
        ),
        responses={
            201: OpenApiResponse(
                description="Payment order created successfully",
                examples=[
                    OpenApiExample(
                        "OrderCreatedExample",
                        value={
                            "order_id": "order_1_1730100000",
                            "amount": 150000,
                            "currency": "INR",
                            "key_id": "rzp_test_placeholder_key",
                            "booking_id": 1,
                            "payment_id": 10,
                        },
                    )
                ],
            ),
            400: OpenApiResponse(description="Booking hold expired or invalid status."),
            403: OpenApiResponse(description="You cannot pay for another user's booking."),
        },
    )
    def post(self, request, *args, **kwargs):
        booking_id = request.data.get("booking_id")
        if not booking_id:
            return Response(
                {"booking_id": "This field is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        order_data = create_payment_order(user=request.user, booking_id=booking_id)
        return Response(order_data, status=status.HTTP_201_CREATED)


@method_decorator(csrf_exempt, name="dispatch")
class RazorpayWebhookView(APIView):
    """
    Public idempotent Razorpay webhook receiver.
    """
    permission_classes = [permissions.AllowAny]
    authentication_classes = []
    throttle_classes = []

    @extend_schema(
        summary="Razorpay Webhook receiver (Idempotent)",
        description="Verifies HMAC SHA256 signature in X-Razorpay-Signature header. Deduplicates by event id. On payment.captured, locks booking with select_for_update, confirms booking, marks slot BOOKED, or marks for refund if expired.",
        responses={
            200: OpenApiResponse(description="Webhook received and processed."),
            400: OpenApiResponse(description="Invalid signature or malformed payload."),
        },
    )
    def post(self, request, *args, **kwargs):
        signature = request.headers.get("X-Razorpay-Signature", "")
        raw_body = request.body

        if not signature or not verify_razorpay_signature(raw_body, signature):
            logger.warning("Invalid Razorpay webhook signature received.")
            return Response(
                {"error": "Invalid webhook signature."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return Response(
                {"error": "Malformed JSON payload."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        event_id = request.headers.get("X-Razorpay-Event-Id") or payload.get("event_id")
        if not event_id:
            event_id = payload.get("payload", {}).get("payment", {}).get("entity", {}).get("id") or str(hash(raw_body))

        result = process_razorpay_webhook(event_id=event_id, payload=payload)
        return Response(result, status=status.HTTP_200_OK)
