import csv
import io
import json

import pytest
from fastapi.testclient import TestClient as _RawTestClient

from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.services.csv_ingestion import (
    PRIMARY_COLUMNS,
    persist_ingestion,
    validate_csv,
)
from backend.app.services.storage import LocalFileStorage
from tests.backend._auth_helpers import TEST_JWT_SECRET, authenticated_client


def TestClient(app, **kwargs):
    if kwargs:
        return _RawTestClient(app, **kwargs)
    return authenticated_client(app)


def make_test_app(storage_root, max_upload_size_bytes=10 * 1024 * 1024):
    settings = Settings(
        environment="test",
        storage_root=storage_root,
        model_artifact_path=storage_root.parent / "missing-model.joblib",
        max_upload_size_bytes=max_upload_size_bytes,
        jwt_secret_key=TEST_JWT_SECRET,
        _env_file=None,
    )
    return create_app(settings)


def make_row(**changes):
    row = {
        "record_id": "SYN-LAYER-0001",
        "farm_id": "SYN-FARM-001",
        "flock_id": "SYN-LAYER-001",
        "recorded_at": "2025-05-01T09:00:00+00:00",
        "placement_date": "2025-01-01",
        "live_birds": "10000",
        "mortality_count": "2",
        "sick_bird_count": "18",
        "activity_level": "0.78",
        "indoor_temp_avg_c": "23.1",
        "indoor_temp_max_c": "25.8",
        "indoor_humidity_avg_pct": "60",
        "indoor_humidity_max_pct": "68",
        "ammonia_ppm": "7.4",
        "water_litres": "2200.00",
        "feed_kg": "1120.00",
        "eggs_collected": "8700",
        "average_egg_weight_g": "58.5",
        "broken_eggs": "80",
        "dirty_eggs": "140",
        "outdoor_temp_c": "19.7",
        "outdoor_humidity_pct": "62",
        "rainfall_mm": "0",
        "wind_speed_kmh": "8.5",
    }
    row.update(changes)
    return row


def make_csv(rows, columns=PRIMARY_COLUMNS):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8")


def upload(client, content, filename="observations.csv"):
    return client.post(
        "/api/v1/ingestions",
        files={"file": (filename, content, "text/csv")},
    )


def test_valid_csv_upload_persists_raw_validated_metadata_and_validation(tmp_path):
    storage_root = tmp_path / "storage"
    content = make_csv([make_row()])
    app = make_test_app(storage_root)

    with TestClient(app) as client:
        response = upload(client, content)

    assert response.status_code == 201
    body = response.json()
    metadata = body["metadata"]
    ingestion_id = metadata["ingestion_id"]
    assert metadata["status"] == "accepted"
    assert metadata["accepted_rows"] == 1
    assert metadata["rejected_rows"] == 0
    assert metadata["original_filename"] == "observations.csv"
    assert any("nullability is not approved" in note for note in body["validation"]["policy_notes"])

    raw_path = storage_root / "uploads" / "ingestions" / ingestion_id / "original.csv"
    processed_root = storage_root / "processed" / "ingestions" / ingestion_id
    assert raw_path.read_bytes() == content
    with (processed_root / "validated.csv").open(newline="", encoding="utf-8") as file:
        validated_rows = list(csv.DictReader(file))
    assert list(validated_rows[0]) == list(PRIMARY_COLUMNS)
    assert validated_rows[0]["record_id"] == "SYN-LAYER-0001"
    assert json.loads((processed_root / "metadata.json").read_text())["ingestion_id"] == ingestion_id
    assert json.loads((processed_root / "validation.json").read_text())["accepted_rows"] == 1


def test_missing_required_columns_is_rejected_and_reported(tmp_path):
    columns = PRIMARY_COLUMNS[:-1]
    row = {field: value for field, value in make_row().items() if field in columns}
    content = make_csv([row], columns=columns)
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        response = upload(client, content)

    assert response.status_code == 422
    body = response.json()
    assert body["validation"]["accepted_rows"] == 0
    assert body["validation"]["rejected_rows"] == 1
    assert any("missing required columns" in error for error in body["validation"]["file_errors"])


def test_reordered_primary_headers_are_rejected(tmp_path):
    columns = tuple(reversed(PRIMARY_COLUMNS))
    content = make_csv([make_row()], columns=columns)
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        response = upload(client, content)

    assert response.status_code == 422
    assert "CSV headers must match the required column order" in response.json()["validation"]["file_errors"]


def test_unsupported_columns_are_rejected(tmp_path):
    columns = (*PRIMARY_COLUMNS, "opening_birds")
    row = {**make_row(), "opening_birds": "10000"}
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        response = upload(client, make_csv([row], columns))

    assert response.status_code == 422
    assert any("unsupported columns" in error for error in response.json()["validation"]["file_errors"])


def test_malformed_csv_is_rejected(tmp_path):
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        response = upload(client, b'"unterminated')

    assert response.status_code == 422
    assert response.json()["validation"]["file_errors"] == ["CSV structure is malformed"]


def test_duplicate_record_ids_are_reported_for_each_occurrence(tmp_path):
    rows = [make_row(), make_row(record_id="SYN-LAYER-0001")]
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        response = upload(client, make_csv(rows))

    assert response.status_code == 422
    reasons = response.json()["validation"]["rejected_row_reasons"]
    duplicate_reasons = [reason for reason in reasons if reason["code"] == "duplicate_record_id"]
    assert {reason["row"] for reason in duplicate_reasons} == {2, 3}
    assert response.json()["validation"]["rejected_rows"] == 2


def test_invalid_timestamp_is_reported(tmp_path):
    row = make_row(recorded_at="yesterday")
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        response = upload(client, make_csv([row]))

    assert response.status_code == 422
    assert any(
        reason["field"] == "recorded_at" and reason["code"] == "invalid_timestamp"
        for reason in response.json()["validation"]["rejected_row_reasons"]
    )


def test_invalid_numeric_value_is_reported(tmp_path):
    row = make_row(water_litres="a lot")
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        response = upload(client, make_csv([row]))

    assert response.status_code == 422
    assert any(
        reason["field"] == "water_litres" and reason["code"] == "invalid_number"
        for reason in response.json()["validation"]["rejected_row_reasons"]
    )


@pytest.mark.parametrize("activity_level", ["-0.01", "1.01"])
def test_activity_level_outside_approved_zero_to_one_scale_is_rejected(
    tmp_path,
    activity_level,
):
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        response = upload(client, make_csv([make_row(activity_level=activity_level)]))

    assert response.status_code == 422
    assert any(
        reason["field"] == "activity_level" and reason["code"] == "physical_bound"
        for reason in response.json()["validation"]["rejected_row_reasons"]
    )


@pytest.mark.parametrize("activity_level", ["0", "1"])
def test_activity_level_inclusive_scale_boundaries_are_accepted(
    activity_level,
):
    result = validate_csv(make_csv([make_row(activity_level=activity_level)]))

    assert result.is_valid


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("sick_bird_count", "10001"),
        ("mortality_count", "10001"),
    ],
)
def test_count_cannot_exceed_live_birds(
    tmp_path,
    field,
    value,
):
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        response = upload(client, make_csv([make_row(**{field: value})]))

    assert response.status_code == 422
    assert any(
        reason["field"] == field and reason["code"] == "count_exceeds_live_birds"
        for reason in response.json()["validation"]["rejected_row_reasons"]
    )


def test_sick_and_mortality_counts_equal_to_live_birds_are_accepted():
    row = make_row(live_birds="10", sick_bird_count="10", mortality_count="10")

    assert validate_csv(make_csv([row])).is_valid


def test_missing_required_value_is_reported_and_batch_is_not_partially_accepted(tmp_path):
    rows = [make_row(), make_row(record_id="SYN-LAYER-0002", feed_kg="")]
    storage_root = tmp_path / "storage"
    app = make_test_app(storage_root)

    with TestClient(app) as client:
        response = upload(client, make_csv(rows))

    assert response.status_code == 422
    body = response.json()
    assert body["validation"]["accepted_rows"] == 0
    assert body["validation"]["rejected_rows"] == 2
    assert any(
        reason["row"] == 3 and reason["field"] == "feed_kg" and reason["code"] == "required"
        for reason in body["validation"]["rejected_row_reasons"]
    )
    ingestion_id = body["metadata"]["ingestion_id"]
    validated = storage_root / "processed" / "ingestions" / ingestion_id / "validated.csv"
    with validated.open(newline="", encoding="utf-8") as file:
        assert list(csv.DictReader(file)) == []


def test_oversized_upload_is_rejected_before_persistence(tmp_path):
    storage_root = tmp_path / "storage"
    app = make_test_app(storage_root, max_upload_size_bytes=20)

    with TestClient(app) as client:
        response = upload(client, b"x" * 21)

    assert response.status_code == 413
    assert not list((storage_root / "uploads").rglob("*"))


def test_generated_storage_names_are_safe_and_reuploads_do_not_overwrite(tmp_path):
    storage_root = tmp_path / "storage"
    content = make_csv([make_row()])
    app = make_test_app(storage_root)

    with TestClient(app) as client:
        first = upload(client, content, filename="..\\outside.csv")
        second = upload(client, content, filename="..\\outside.csv")

    first_id = first.json()["metadata"]["ingestion_id"]
    second_id = second.json()["metadata"]["ingestion_id"]
    assert first_id != second_id
    assert first.json()["metadata"]["original_filename"] == "outside.csv"
    assert (storage_root / "uploads" / "ingestions" / first_id / "original.csv").read_bytes() == content
    assert (storage_root / "uploads" / "ingestions" / second_id / "original.csv").read_bytes() == content


def test_ingestion_result_is_retrievable_by_identifier(tmp_path):
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        uploaded = upload(client, make_csv([make_row()]))
        ingestion_id = uploaded.json()["metadata"]["ingestion_id"]
        response = client.get(f"/api/v1/ingestions/{ingestion_id}")

    assert response.status_code == 200
    assert response.json()["metadata"]["ingestion_id"] == ingestion_id
    assert response.json()["validation"]["accepted_rows"] == 1


def test_persistence_failure_rolls_back_previously_written_ingestion_artifacts(tmp_path):
    class FailingStorage(LocalFileStorage):
        def write_bytes(self, area, relative_path, content):
            if str(relative_path).endswith("metadata.json"):
                raise OSError("simulated metadata write failure")
            return super().write_bytes(area, relative_path, content)

    storage_root = tmp_path / "storage"
    storage = FailingStorage(storage_root)
    storage.ensure_directories()
    content = make_csv([make_row()])
    result = validate_csv(content)

    with pytest.raises(OSError, match="simulated metadata write failure"):
        persist_ingestion(storage, "observations.csv", content, result)

    assert not [path for path in storage_root.rglob("*") if path.is_file()]


def test_invalid_ingestion_result_is_retrievable_with_rejection_reasons(tmp_path):
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        uploaded = upload(client, make_csv([make_row(live_birds="-3")]))
        ingestion_id = uploaded.json()["metadata"]["ingestion_id"]
        response = client.get(f"/api/v1/ingestions/{ingestion_id}")

    assert response.status_code == 200
    assert response.json()["metadata"]["status"] == "rejected"
    assert response.json()["validation"]["rejected_row_reasons"][0]["code"] == "negative_value"


def test_non_csv_file_is_rejected_without_internal_details(tmp_path):
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        response = upload(client, b"not csv", filename="payload.bin")

    assert response.status_code == 415
    assert response.json() == {"detail": "Only .csv files are supported"}
