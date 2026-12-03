import django_filters

from venues.models import Venue


class VenueFilter(django_filters.FilterSet):
    min_price = django_filters.NumberFilter(field_name="price_per_slot", lookup_expr="gte")
    max_price = django_filters.NumberFilter(field_name="price_per_slot", lookup_expr="lte")
    category = django_filters.CharFilter(field_name="category", lookup_expr="iexact")
    location = django_filters.CharFilter(field_name="location", lookup_expr="icontains")

    class Meta:
        model = Venue
        fields = ["category", "location", "min_price", "max_price"]

