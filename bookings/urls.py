from django.urls import path

from bookings.views import BookingCancelView, BookingListCreateView

app_name = "bookings"

urlpatterns = [
    path("", BookingListCreateView.as_view(), name="booking-list-create"),
    path("<int:pk>/cancel/", BookingCancelView.as_view(), name="booking-cancel"),
]
