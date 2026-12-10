from django.shortcuts import render


def index_view(request):
    return render(request, "venue_list.html")


def login_view(request):
    return render(request, "login.html")


def register_view(request):
    return render(request, "register.html")


def venue_detail_page(request, pk: int):
    return render(request, "venue_detail.html", {"venue_id": pk})


def checkout_page(request, booking_id: int):
    return render(request, "checkout.html", {"booking_id": booking_id})


def my_bookings_page(request):
    return render(request, "my_bookings.html")


def dashboard_page(request):
    return render(request, "dashboard.html")


def payment_history_page(request):
    return render(request, "payment_history.html")


def receipt_page(request, booking_id: int):
    return render(request, "receipt.html", {"booking_id": booking_id})

