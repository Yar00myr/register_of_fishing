from datetime import date
from decimal import Decimal

import pytest
from django.urls import reverse

from main.models import Catch, FishingTrip
from main.selectors import get_chart_data


@pytest.fixture
def two_months(db, fish_type, fish_type_2):
    june = FishingTrip.objects.create(country_code="UA", date=date(2024, 6, 15))
    july = FishingTrip.objects.create(country_code="PL", date=date(2024, 7, 2))
    Catch.objects.create(fishing_trip=june, fish_type=fish_type, weight=Decimal("2.50"))
    Catch.objects.create(fishing_trip=june, fish_type=fish_type, weight=None)
    Catch.objects.create(fishing_trip=july, fish_type=fish_type_2, weight=Decimal("1.00"))


def test_chart_data_empty(db):
    data = get_chart_data()

    assert data["fish"]["labels"] == []
    assert data["months"]["labels"] == []
    assert data["countries"]["labels"] == []


def test_chart_data_by_fish(two_months):
    fish = get_chart_data()["fish"]

    assert fish["labels"] == ["Carp", "Pike"]
    assert fish["fish"] == [2, 1]
    assert fish["weight"] == [2.5, 1.0]


def test_chart_data_by_month_with_cumulative_weight(two_months):
    months = get_chart_data()["months"]

    assert months["labels"] == ["Jun 2024", "Jul 2024"]
    assert months["trips"] == [1, 1]
    assert months["fish"] == [2, 1]
    assert months["cumulative"] == [2.5, 3.5]


def test_chart_data_countries_use_names(two_months):
    countries = get_chart_data()["countries"]

    assert countries["labels"] == ["Ukraine", "Poland"]
    assert countries["fish"] == [2, 1]


def test_trip_without_catches_counts_as_trip_not_fish(db):
    FishingTrip.objects.create(country_code="UA", date=date(2024, 6, 1))

    months = get_chart_data()["months"]

    assert months["trips"] == [1]
    assert months["fish"] == [0]


def test_homepage_embeds_chart_data(auth_client, two_months):
    response = auth_client.get(reverse("main:homepage"))

    assert response.status_code == 200
    assert b'id="chart-data"' in response.content
    assert b"Jun 2024" in response.content