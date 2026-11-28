import io
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from main.models import Catch, CatchPhoto, FishingTrip


def messages_of(response):
    return [str(m) for m in response.context["messages"]]


def catch_formset(*rows, initial=0):
    data = {
        "form-TOTAL_FORMS": len(rows),
        "form-INITIAL_FORMS": initial,
        "form-MIN_NUM_FORMS": 0,
        "form-MAX_NUM_FORMS": 100,
    }
    for i, row in enumerate(rows):
        for key, value in row.items():
            data[f"form-{i}-{key}"] = value
    return data


def trip_payload(*rows, initial=0, **overrides):
    payload = {"name": "Lake trip", "country_code": "PL", "date": "2024-07-01"}
    payload.update(overrides)
    payload.update(catch_formset(*rows, initial=initial))
    return payload


def photo_formset(*rows, initial=0):
    data = {
        "photos-TOTAL_FORMS": len(rows),
        "photos-INITIAL_FORMS": initial,
        "photos-MIN_NUM_FORMS": 0,
        "photos-MAX_NUM_FORMS": 10,
    }
    for i, row in enumerate(rows):
        for key, value in row.items():
            data[f"photos-{i}-{key}"] = value
    return data


def image_file(name="fish.png"):
    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), "blue").save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), content_type="image/png")


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.fixture
def trips(db):
    return [
        FishingTrip.objects.create(name="A", country_code="PL", date=date(2024, 1, 1)),
        FishingTrip.objects.create(name="B", country_code="UA", date=date(2024, 3, 1)),
        FishingTrip.objects.create(name="C", country_code="GB", date=date(2024, 2, 1)),
    ]


@pytest.mark.parametrize(
    ("method", "name", "args"),
    [
        ("get", "main:fishingtrip-list", []),
        ("get", "main:fishingtrip-detail", [1]),
        ("get", "main:fishingtrip-add", []),
        ("post", "main:fishingtrip-add", []),
        ("get", "main:fishingtrip-edit", [1]),
        ("post", "main:fishingtrip-edit", [1]),
        ("post", "main:fishingtrip-delete", [1]),
        ("get", "main:catch-photos", [1]),
        ("post", "main:catch-photos", [1]),
    ],
)
def test_anonymous_user_is_redirected_to_login(client, db, method, name, args):
    response = getattr(client, method)(reverse(name, args=args))

    assert response.status_code == 302
    assert response["Location"].startswith(reverse("main:login"))


class TestTripList:
    url = "main:fishingtrip-list"

    def test_default_sort_is_newest_first(self, auth_client, trips):
        response = auth_client.get(reverse(self.url))

        assert [t.name for t in response.context["trips"]] == ["B", "C", "A"]

    @pytest.mark.parametrize(
        ("sort", "expected"),
        [
            ("date", ["A", "C", "B"]),
            ("-date", ["B", "C", "A"]),
            ("country", ["C", "A", "B"]),  # GB, PL, UA
            ("-country", ["B", "A", "C"]),
        ],
    )
    def test_sort_options(self, auth_client, trips, sort, expected):
        response = auth_client.get(reverse(self.url), {"sort": sort})

        assert [t.name for t in response.context["trips"]] == expected

    @pytest.mark.parametrize("bad", ["", "name", "-date; DROP TABLE", "country_code"])
    def test_unknown_sort_falls_back_to_default(self, auth_client, trips, bad):
        response = auth_client.get(reverse(self.url), {"sort": bad})

        assert response.status_code == 200
        assert [t.name for t in response.context["trips"]] == ["B", "C", "A"]

    def test_active_button_points_to_opposite_order(self, auth_client, trips):
        response = auth_client.get(reverse(self.url), {"sort": "country"})
        buttons = {b["label"]: b for b in response.context["sort_buttons"]}

        assert buttons["Country A→Z"]["active"] is True
        assert buttons["Country A→Z"]["target"] == "-country"
        assert buttons["Date ↓"]["active"] is False
        assert buttons["Date ↓"]["target"] == "-date"

    def test_exactly_one_button_is_active(self, auth_client, trips):
        response = auth_client.get(reverse(self.url))

        assert sum(b["active"] for b in response.context["sort_buttons"]) == 1

    def test_empty_list(self, auth_client, db):
        response = auth_client.get(reverse(self.url))

        assert response.status_code == 200
        assert b"No trips yet." in response.content


class TestTripDetail:

    def test_shows_trip_and_summary(self, auth_client, trip, catch):
        response = auth_client.get(reverse("main:fishingtrip-detail", args=[trip.pk]))

        assert response.status_code == 200
        assert response.context["trip"] == trip
        summary = response.context["catch_summary"]
        assert summary["total_amount"] == 1
        assert summary["total_weight"] == Decimal("1.50")

    def test_trip_without_catches(self, auth_client, trip):
        response = auth_client.get(reverse("main:fishingtrip-detail", args=[trip.pk]))

        assert response.context["catch_summary"]["rows"] == []
        assert b"No catches yet" in response.content

    def test_unknown_trip_is_404(self, auth_client, db):
        response = auth_client.get(reverse("main:fishingtrip-detail", args=[999]))

        assert response.status_code == 404


class TestTripDelete:
    def url(self, trip):
        return reverse("main:fishingtrip-delete", args=[trip.pk])

    def test_get_not_allowed(self, auth_client, trip):
        assert auth_client.get(self.url(trip)).status_code == 405
        assert FishingTrip.objects.filter(pk=trip.pk).exists()

    def test_deletes_trip_with_catches_and_redirects(self, auth_client, trip, catch):
        response = auth_client.post(self.url(trip))

        assert response.status_code == 302
        assert response["Location"] == reverse("main:fishingtrip-list")
        assert not FishingTrip.objects.filter(pk=trip.pk).exists()
        assert not Catch.objects.filter(pk=catch.pk).exists()

    def test_success_message(self, auth_client, trip):
        response = auth_client.post(self.url(trip), follow=True)

        assert any("deleted" in m for m in messages_of(response))

    def test_unknown_trip_is_404(self, auth_client, db):
        response = auth_client.post(reverse("main:fishingtrip-delete", args=[999]))

        assert response.status_code == 404


class TestTripCreate:
    url = "main:fishingtrip-add"

    def test_anonymous_post_creates_nothing(self, client, db):
        response = client.post(reverse(self.url), trip_payload())

        assert response.status_code == 302
        assert not FishingTrip.objects.exists()

    def test_get_renders_empty_forms(self, auth_client, db):
        response = auth_client.get(reverse(self.url))

        assert response.status_code == 200
        assert response.context["is_edit"] is False
        assert len(response.context["formset"].forms) == 0
        assert b"Create Fishing Trip" in response.content

    def test_creates_trip_with_catches(self, auth_client, fish_type, fish_type_2):
        payload = trip_payload(
            {"fish_type": fish_type.pk, "weight": "2.50"},
            {"fish_type": fish_type_2.pk, "weight": ""},
        )

        response = auth_client.post(reverse(self.url), payload)

        assert response.status_code == 302
        assert response["Location"] == reverse("main:fishingtrip-list")
        trip = FishingTrip.objects.get()
        assert (trip.name, trip.country_code) == ("Lake trip", "PL")
        assert trip.catches.count() == 2
        assert trip.catches.get(fish_type=fish_type).weight == Decimal("2.50")
        assert trip.catches.get(fish_type=fish_type_2).weight is None

    def test_creates_trip_without_catches(self, auth_client, db):
        response = auth_client.post(reverse(self.url), trip_payload())

        assert response.status_code == 302
        assert FishingTrip.objects.get().catches.count() == 0

    def test_success_message(self, auth_client, db):
        response = auth_client.post(reverse(self.url), trip_payload(), follow=True)

        assert "Trip added successfully!" in messages_of(response)

    def test_future_date_is_rejected(self, auth_client, db):
        tomorrow = (timezone.localdate() + timedelta(days=1)).isoformat()

        response = auth_client.post(reverse(self.url), trip_payload(date=tomorrow))

        assert response.status_code == 200
        assert "date" in response.context["form"].errors
        assert not FishingTrip.objects.exists()

    def test_today_is_accepted(self, auth_client, db):
        today = timezone.localdate().isoformat()

        response = auth_client.post(reverse(self.url), trip_payload(date=today))

        assert response.status_code == 302

    def test_invalid_catch_blocks_whole_save(self, auth_client, fish_type):
        payload = trip_payload({"fish_type": fish_type.pk, "weight": "0"})

        response = auth_client.post(reverse(self.url), payload)

        assert response.status_code == 200
        assert response.context["formset"].errors[0]["weight"]
        assert not FishingTrip.objects.exists()
        assert not Catch.objects.exists()

    def test_invalid_form_keeps_entered_catches(self, auth_client, fish_type):
        payload = trip_payload(
            {"fish_type": fish_type.pk, "weight": "3.00"}, date="not-a-date"
        )

        response = auth_client.post(reverse(self.url), payload)

        assert response.status_code == 200
        assert len(response.context["formset"].forms) == 1
        assert not FishingTrip.objects.exists()

    def test_missing_fish_type_is_rejected(self, auth_client, db):
        response = auth_client.post(
            reverse(self.url), trip_payload({"fish_type": "", "weight": "1"})
        )

        assert response.status_code == 200
        assert not FishingTrip.objects.exists()

    def test_too_many_catches_is_rejected(self, auth_client, fish_type):
        rows = [{"fish_type": fish_type.pk, "weight": "1"}] * 101

        response = auth_client.post(reverse(self.url), trip_payload(*rows))

        assert response.status_code == 200
        assert not FishingTrip.objects.exists()

    def test_unknown_country_is_rejected(self, auth_client, db):
        response = auth_client.post(reverse(self.url), trip_payload(country_code="ZZ"))

        assert response.status_code == 200
        assert not FishingTrip.objects.exists()


class TestTripUpdate:
    def url(self, trip):
        return reverse("main:fishingtrip-edit", args=[trip.pk])

    def existing_row(self, catch, **overrides):
        row = {
            "id": catch.pk,
            "fishing_trip": catch.fishing_trip_id,
            "fish_type": catch.fish_type_id,
            "weight": str(catch.weight),
        }
        row.update(overrides)
        return row

    def test_get_prefills_forms(self, auth_client, trip, catch):
        response = auth_client.get(self.url(trip))

        assert response.status_code == 200
        assert response.context["is_edit"] is True
        assert response.context["form"].instance == trip
        assert [f.instance for f in response.context["formset"].forms] == [catch]
        assert b"Edit Fishing Trip" in response.content

    def test_updates_trip_fields(self, auth_client, trip, catch):
        payload = trip_payload(
            self.existing_row(catch), initial=1, name="Renamed", country_code="GB"
        )

        response = auth_client.post(self.url(trip), payload)

        assert response.status_code == 302
        assert response["Location"] == reverse(
            "main:fishingtrip-detail", kwargs={"pk": trip.pk}
        )
        trip.refresh_from_db()
        assert (trip.name, trip.country_code) == ("Renamed", "GB")

    def test_success_message(self, auth_client, trip, catch):
        payload = trip_payload(self.existing_row(catch), initial=1)

        response = auth_client.post(self.url(trip), payload, follow=True)

        assert "Trip updated successfully!" in messages_of(response)

    def test_edits_existing_catch(self, auth_client, trip, catch, fish_type_2):
        row = self.existing_row(catch, fish_type=fish_type_2.pk, weight="9.99")

        auth_client.post(self.url(trip), trip_payload(row, initial=1))

        catch.refresh_from_db()
        assert catch.fish_type == fish_type_2
        assert catch.weight == Decimal("9.99")
        assert trip.catches.count() == 1

    def test_adds_new_catch(self, auth_client, trip, catch, fish_type_2):
        payload = trip_payload(
            self.existing_row(catch),
            {"fish_type": fish_type_2.pk, "weight": "4.00"},
            initial=1,
        )

        auth_client.post(self.url(trip), payload)

        assert trip.catches.count() == 2
        assert trip.catches.filter(fish_type=fish_type_2, weight="4.00").exists()

    def test_deletes_catch_marked_for_deletion(self, auth_client, trip, catch):
        payload = trip_payload(self.existing_row(catch, DELETE="on"), initial=1)

        response = auth_client.post(self.url(trip), payload)

        assert response.status_code == 302
        assert not Catch.objects.filter(pk=catch.pk).exists()
        assert FishingTrip.objects.filter(pk=trip.pk).exists()

    def test_invalid_post_changes_nothing(self, auth_client, trip, catch):
        payload = trip_payload(
            self.existing_row(catch, weight="-5"), initial=1, name="Should not save"
        )

        response = auth_client.post(self.url(trip), payload)

        assert response.status_code == 200
        assert response.context["is_edit"] is True
        trip.refresh_from_db()
        catch.refresh_from_db()
        assert trip.name == "Summer fishing"
        assert catch.weight == Decimal("1.50")

    def test_unknown_trip_is_404(self, auth_client, db):
        assert (
            auth_client.get(reverse("main:fishingtrip-edit", args=[999])).status_code
            == 404
        )
        assert (
            auth_client.post(
                reverse("main:fishingtrip-edit", args=[999]), trip_payload()
            ).status_code
            == 404
        )


class TestCatchPhotos:
    def url(self, catch):
        return reverse("main:catch-photos", args=[catch.pk])

    def test_get_renders_formset(self, auth_client, catch):
        response = auth_client.get(self.url(catch))

        assert response.status_code == 200
        assert response.context["catch"] == catch
        assert len(response.context["formset"].forms) == 1

    def test_unknown_catch_is_404(self, auth_client, db):
        assert (
            auth_client.get(reverse("main:catch-photos", args=[999])).status_code == 404
        )

    def test_uploads_photo(self, auth_client, catch):
        payload = photo_formset({"photo": image_file(), "caption": "Big one"})

        response = auth_client.post(self.url(catch), payload)

        assert response.status_code == 302
        assert response["Location"] == reverse(
            "main:fishingtrip-detail", kwargs={"pk": catch.fishing_trip_id}
        )
        photo = CatchPhoto.objects.get()
        assert photo.catch == catch
        assert photo.caption == "Big one"
        assert photo.photo.name.startswith(f"catches/{catch.pk}/")

    def test_success_message(self, auth_client, catch):
        payload = photo_formset({"photo": image_file(), "caption": ""})

        response = auth_client.post(self.url(catch), payload, follow=True)

        assert "Photos saved!" in messages_of(response)

    def test_empty_extra_form_saves_nothing(self, auth_client, catch):
        response = auth_client.post(self.url(catch), photo_formset({"caption": ""}))

        assert response.status_code == 302
        assert not CatchPhoto.objects.exists()

    def test_rejects_non_image(self, auth_client, catch):
        fake = SimpleUploadedFile(
            "note.txt", b"not an image", content_type="text/plain"
        )

        response = auth_client.post(self.url(catch), photo_formset({"photo": fake}))

        assert response.status_code == 200
        assert response.context["formset"].errors[0]["photo"]
        assert not CatchPhoto.objects.exists()

    def test_deletes_photo(self, auth_client, catch):
        photo = CatchPhoto.objects.create(catch=catch, photo="catches/1/old.jpg")
        payload = photo_formset(
            {"id": photo.pk, "catch": catch.pk, "caption": "", "DELETE": "on"},
            initial=1,
        )

        response = auth_client.post(self.url(catch), payload)

        assert response.status_code == 302
        assert not CatchPhoto.objects.exists()

    def test_more_than_ten_photos_is_rejected(self, auth_client, catch):
        rows = [{"photo": image_file(f"{i}.png"), "caption": ""} for i in range(11)]

        response = auth_client.post(self.url(catch), photo_formset(*rows))

        assert response.status_code == 200
        assert not CatchPhoto.objects.exists()
