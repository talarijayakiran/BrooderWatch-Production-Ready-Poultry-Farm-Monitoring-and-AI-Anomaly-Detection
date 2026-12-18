import csv
import io
import json

import pytest
from fastapi.testclient import TestClient as _RawTestClient

from backend.app.core.config import Settings
from backend.app.main import create_app
from backend.app.services.csv_ingestion import PRIMARY_COLUMNS
from backend.app.services.observations import (
    ObservationReader,
    ObservationSourceNotFound,
    ObservationSourceUnavailable,
)
from tests.backend._auth_helpers import TEST_JWT_SECRET, authenticated_client


def TestClient(app, **kwargs):
    if kwargs:
        return _RawTestClient(app, **kwargs)
    return authenticated_client(app)


def make_row(**changes):
    row = {
        "record_id": "OBS-001",
        "farm_id": "FARM-001",
        "flock_id": "FLOCK-001",
        "recorded_at": "2025-05-01T09:00:00+00:00",
        "placement_date": "2025-01-01",
        "live_birds": "1000",
        "mortality_count": "2",
        "sick_bird_count": "3",
        "activity_level": "0.78",
        "indoor_temp_avg_c": "23.1",
        "indoor_temp_max_c": "25.8",
        "indoor_humidity_avg_pct": "60",
        "indoor_humidity_max_pct": "68",
        "ammonia_ppm": "7.4",
        "water_litres": "220.50",
        "feed_kg": "112.25",
        "eggs_collected": "870",
        "average_egg_weight_g": "58.5",
        "broken_eggs": "8",
        "dirty_eggs": "14",
        "outdoor_temp_c": "19.7",
        "outdoor_humidity_pct": "62",
        "rainfall_mm": "0",
        "wind_speed_kmh": "8.5",
    }
    row.update(changes)
    return row


def make_csv(rows):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=PRIMARY_COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8")


def make_test_app(storage_root):
    settings = Settings(
        environment="test",
        storage_root=storage_root,
        model_artifact_path=storage_root.parent / "missing-model.joblib",
        jwt_secret_key=TEST_JWT_SECRET,
        _env_file=None,
    )
    return create_app(settings)


def upload(client, rows, filename="observations.csv"):
    return client.post(
        "/api/v1/ingestions",
        files={"file": (filename, make_csv(rows), "text/csv")},
    )


def write_base_source(storage_root, rows):
    (storage_root / "raw").mkdir(parents=True)
    (storage_root / "configs").mkdir()
    (storage_root / "raw" / "layer_observations.csv").write_bytes(make_csv(rows))
    (storage_root / "dataset_manifest.json").write_text(
        json.dumps(
            {
                "synthetic": True,
                "farm_id": "SYN-FARM-001",
                "flock_id": "SYN-LAYER-001",
            }
        ),
        encoding="utf-8",
    )
    (storage_root / "configs" / "farm_config.json").write_text(
        json.dumps(
            {
                "synthetic": True,
                "farm_id": "SYN-FARM-001",
                "display_name": "Synthetic Demonstration Farm",
            }
        ),
        encoding="utf-8",
    )
    (storage_root / "configs" / "flock_config.json").write_text(
        json.dumps(
            {
                "synthetic": True,
                "farm_id": "SYN-FARM-001",
                "flock_id": "SYN-LAYER-001",
                "flock_type": "layer",
                "placement_date": "2025-01-01",
            }
        ),
        encoding="utf-8",
    )


def accepted_batch(tmp_path, rows):
    storage_root = tmp_path / "storage"
    app = make_test_app(storage_root)
    with TestClient(app) as client:
        response = upload(client, rows)
    return storage_root, response.json()["metadata"]["ingestion_id"]


def overwrite_validated_batch(storage_root, ingestion_id, rows):
    path = storage_root / "processed" / "ingestions" / ingestion_id / "validated.csv"
    path.write_bytes(make_csv(rows))


def test_read_ingestion_batch_returns_complete_records_and_provenance(tmp_path):
    storage_root, ingestion_id = accepted_batch(tmp_path, [make_row()])

    records = ObservationReader(storage_root).read_ingestion_batch(ingestion_id)

    assert len(records) == 1
    assert records[0].record_id == "OBS-001"
    assert records[0].source_id == f"ingestion:{ingestion_id}"
    assert records[0].provenance == "csv_import_unverified"
    assert records[0].synthetic is None


def test_read_ingestion_batch_does_not_truncate_at_200(tmp_path):
    rows = [make_row(record_id=f"OBS-{index:04d}") for index in range(237)]
    storage_root, ingestion_id = accepted_batch(tmp_path, rows)

    records = ObservationReader(storage_root).read_ingestion_batch(ingestion_id)

    assert len(records) == 237
    assert {record.record_id for record in records} == {row["record_id"] for row in rows}


def test_read_ingestion_batch_rejects_rejected_or_unknown_ids(tmp_path):
    storage_root, rejected_id = accepted_batch(
        tmp_path, [make_row(mortality_count="-1")]
    )
    reader = ObservationReader(storage_root)

    with pytest.raises(ObservationSourceNotFound):
        reader.read_ingestion_batch(rejected_id)
    with pytest.raises(ObservationSourceNotFound):
        reader.read_ingestion_batch("00000000-0000-0000-0000-000000000000")
    with pytest.raises(ObservationSourceNotFound):
        reader.read_ingestion_batch("not-an-ingestion-id")


def test_read_ingestion_batch_handles_empty_validated_batch(tmp_path):
    storage_root, ingestion_id = accepted_batch(tmp_path, [])

    assert ObservationReader(storage_root).read_ingestion_batch(ingestion_id) == []


@pytest.mark.parametrize(
    "identity_change",
    [
        {"farm_id": "FARM-002"},
        {"flock_id": "FLOCK-002"},
    ],
)
def test_read_ingestion_batch_rejects_mixed_farm_or_flock(
    tmp_path, identity_change
):
    rows = [
        make_row(record_id="OBS-001"),
        make_row(record_id="OBS-002", **identity_change),
    ]
    storage_root, ingestion_id = accepted_batch(tmp_path, rows[:1])
    overwrite_validated_batch(storage_root, ingestion_id, rows)

    with pytest.raises(ObservationSourceUnavailable):
        ObservationReader(storage_root).read_ingestion_batch(ingestion_id)


def test_read_ingestion_batch_rejects_malformed_validated_records(tmp_path):
    storage_root, ingestion_id = accepted_batch(tmp_path, [make_row()])
    overwrite_validated_batch(
        storage_root, ingestion_id, [make_row(activity_level="not-a-number")]
    )

    with pytest.raises(ObservationSourceUnavailable):
        ObservationReader(storage_root).read_ingestion_batch(ingestion_id)


def test_read_ingestion_batch_rejects_duplicate_record_ids(tmp_path):
    storage_root, ingestion_id = accepted_batch(tmp_path, [make_row()])
    overwrite_validated_batch(
        storage_root,
        ingestion_id,
        [make_row(record_id="OBS-DUPLICATE"), make_row(record_id="OBS-DUPLICATE")],
    )

    with pytest.raises(ObservationSourceUnavailable):
        ObservationReader(storage_root).read_ingestion_batch(ingestion_id)


def test_read_ingestion_batch_rejects_missing_validated_csv(tmp_path):
    storage_root, ingestion_id = accepted_batch(tmp_path, [make_row()])
    validated_path = (
        storage_root / "processed" / "ingestions" / ingestion_id / "validated.csv"
    )
    validated_path.unlink()

    with pytest.raises(ObservationSourceUnavailable):
        ObservationReader(storage_root).read_ingestion_batch(ingestion_id)


def test_read_ingestion_batch_rejects_existing_directory_without_metadata(tmp_path):
    storage_root, ingestion_id = accepted_batch(tmp_path, [make_row()])
    metadata_path = (
        storage_root / "processed" / "ingestions" / ingestion_id / "metadata.json"
    )
    metadata_path.unlink()

    with pytest.raises(ObservationSourceUnavailable):
        ObservationReader(storage_root).read_ingestion_batch(ingestion_id)


def test_read_ingestion_batch_rejects_malformed_ingestion_metadata(tmp_path):
    storage_root, ingestion_id = accepted_batch(tmp_path, [make_row()])
    metadata_path = (
        storage_root / "processed" / "ingestions" / ingestion_id / "metadata.json"
    )
    metadata_path.write_text("{not valid json", encoding="utf-8")

    with pytest.raises(ObservationSourceUnavailable):
        ObservationReader(storage_root).read_ingestion_batch(ingestion_id)


def test_read_ingestion_batch_is_chronological_and_isolated_from_other_sources(
    tmp_path,
):
    storage_root = tmp_path / "storage"
    write_base_source(
        storage_root,
        [make_row(record_id="BASE-OBS", farm_id="SYN-FARM-001", flock_id="SYN-LAYER-001")],
    )
    app = make_test_app(storage_root)
    target_rows = [
        make_row(record_id="OBS-LATE", recorded_at="2025-05-03T09:00:00+00:00"),
        make_row(record_id="OBS-EARLY", recorded_at="2025-05-01T09:00:00+00:00"),
    ]
    with TestClient(app) as client:
        target_id = upload(client, target_rows).json()["metadata"]["ingestion_id"]
        upload(
            client,
            [make_row(record_id="OTHER-OBS", farm_id="FARM-OTHER", flock_id="FLOCK-OTHER")],
        )

    records = ObservationReader(storage_root).read_ingestion_batch(target_id)

    assert [record.record_id for record in records] == ["OBS-EARLY", "OBS-LATE"]
    assert {record.source_id for record in records} == {f"ingestion:{target_id}"}
    assert all(record.record_id not in {"BASE-OBS", "OTHER-OBS"} for record in records)


def test_read_ingestion_batch_orders_equal_timestamps_deterministically(tmp_path):
    same_timestamp = "2025-05-01T09:00:00+00:00"
    rows = [
        make_row(record_id="OBS-Z", recorded_at=same_timestamp),
        make_row(record_id="OBS-A", recorded_at=same_timestamp),
    ]
    storage_root, ingestion_id = accepted_batch(tmp_path, rows)

    records = ObservationReader(storage_root).read_ingestion_batch(ingestion_id)

    assert [record.record_id for record in records] == ["OBS-A", "OBS-Z"]


def test_accepted_csv_is_discovered_with_unverified_provenance(tmp_path):
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        uploaded = upload(client, [make_row()])
        assert uploaded.status_code == 201

        farms = client.get("/api/v1/farms")
        flocks = client.get("/api/v1/farms/FARM-001/flocks")

    assert farms.status_code == 200
    assert farms.json()["farms"] == [
        {
            "farm_id": "FARM-001",
            "display_name": "FARM-001",
            "source_count": 1,
            "observation_count": 1,
        }
    ]
    assert flocks.status_code == 200
    flock = flocks.json()["flocks"][0]
    assert flock["flock_id"] == "FLOCK-001"
    assert flock["flock_type"] is None
    assert flock["placement_date"] == "2025-01-01"
    assert flock["sources"][0]["provenance"] == "csv_import_unverified"
    assert flock["sources"][0]["synthetic"] is None
    assert "source not verified" in flock["sources"][0]["label"]


def test_observation_filters_order_pagination_and_raw_counts(tmp_path):
    app = make_test_app(tmp_path / "storage")
    rows = [
        make_row(record_id="OBS-001", recorded_at="2025-05-01T09:00:00+00:00"),
        make_row(
            record_id="OBS-002",
            recorded_at="2025-05-02T09:00:00+00:00",
            mortality_count="7",
        ),
        make_row(record_id="OBS-003", recorded_at="2025-05-03T09:00:00+00:00"),
    ]

    with TestClient(app) as client:
        assert upload(client, rows).status_code == 201
        source_id = client.get("/api/v1/farms/FARM-001/flocks").json()["flocks"][0][
            "sources"
        ][0]["source_id"]
        response = client.get(
            "/api/v1/farms/FARM-001/observations",
            params={
                "flock_id": "FLOCK-001",
                "source_id": source_id,
                "start_date": "2025-05-01",
                "end_date": "2025-05-02",
                "sort": "asc",
                "limit": 1,
                "offset": 1,
            },
        )
        descending = client.get(
            "/api/v1/farms/FARM-001/observations",
            params={"flock_id": "FLOCK-001", "source_id": source_id},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_count"] == 2
    assert [row["record_id"] for row in payload["observations"]] == ["OBS-002"]
    record = payload["observations"][0]
    assert record["recorded_at"] == "2025-05-02T09:00:00Z"
    assert record["mortality_count"] == 7
    assert record["source_id"] == source_id
    assert record["synthetic"] is None
    assert record["provenance"] == "csv_import_unverified"
    assert "mortality_rate" not in record
    assert descending.status_code == 200
    assert descending.json()["observations"][0]["record_id"] == "OBS-003"


def test_valid_flock_with_no_matching_observations_returns_empty_page(tmp_path):
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        assert upload(client, [make_row()]).status_code == 201
        response = client.get(
            "/api/v1/farms/FARM-001/observations",
            params={
                "flock_id": "FLOCK-001",
                "start_date": "2025-06-01",
                "end_date": "2025-06-30",
            },
        )

    assert response.status_code == 200
    assert response.json()["total_count"] == 0
    assert response.json()["observations"] == []


def test_unknown_farm_and_flock_have_distinct_not_found_responses(tmp_path):
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        assert upload(client, [make_row()]).status_code == 201
        unknown_farm = client.get("/api/v1/farms/MISSING/flocks")
        unknown_flock = client.get(
            "/api/v1/farms/FARM-001/observations",
            params={"flock_id": "MISSING"},
        )

    assert unknown_farm.status_code == 404
    assert unknown_farm.json()["detail"] == "Farm was not found"
    assert unknown_flock.status_code == 404
    assert unknown_flock.json()["detail"] == "Flock was not found"


def test_flock_from_another_farm_is_rejected(tmp_path):
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        assert upload(client, [make_row()]).status_code == 201
        assert upload(
            client,
            [
                make_row(
                    record_id="OBS-OTHER",
                    farm_id="FARM-002",
                    flock_id="FLOCK-002",
                )
            ],
        ).status_code == 201
        response = client.get(
            "/api/v1/farms/FARM-001/observations",
            params={"flock_id": "FLOCK-002"},
        )

    assert response.status_code == 422
    assert response.json()["detail"] == "The flock does not belong to the selected farm"


def test_invalid_date_range_is_rejected(tmp_path):
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        assert upload(client, [make_row()]).status_code == 201
        response = client.get(
            "/api/v1/farms/FARM-001/observations",
            params={
                "flock_id": "FLOCK-001",
                "start_date": "2025-06-01",
                "end_date": "2025-05-01",
            },
        )

    assert response.status_code == 422
    assert response.json()["detail"] == "Observation query is invalid"


def test_missing_sources_return_service_unavailable(tmp_path):
    app = make_test_app(tmp_path / "empty-storage")

    with TestClient(app) as client:
        response = client.get("/api/v1/farms")

    assert response.status_code == 503
    assert response.json()["detail"] == "Farm observation data is unavailable"


def test_rejected_import_is_not_discovered_as_observation_source(tmp_path):
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        invalid_csv = b"record_id,farm_id\nOBS-001,FARM-001\n"
        rejected = client.post(
            "/api/v1/ingestions",
            files={"file": ("invalid.csv", invalid_csv, "text/csv")},
        )
        response = client.get("/api/v1/farms")

    assert rejected.status_code == 422
    assert response.status_code == 503


def test_configured_base_dataset_is_disclosed_as_synthetic_and_layer(tmp_path):
    storage_root = tmp_path / "storage"
    write_base_source(
        storage_root,
        [
            make_row(
                farm_id="SYN-FARM-001",
                flock_id="SYN-LAYER-001",
                record_id="SYN-LAYER-0001",
            )
        ],
    )
    app = make_test_app(storage_root)

    with TestClient(app) as client:
        flocks = client.get("/api/v1/farms/SYN-FARM-001/flocks")
        observations = client.get(
            "/api/v1/farms/SYN-FARM-001/observations",
            params={"flock_id": "SYN-LAYER-001", "source_id": "synthetic-base"},
        )

    assert flocks.status_code == 200
    flock = flocks.json()["flocks"][0]
    assert flock["flock_type"] == "layer"
    assert flock["sources"][0]["synthetic"] is True
    assert flock["sources"][0]["provenance"] == "synthetic_dataset"
    assert observations.status_code == 200
    assert observations.json()["observations"][0]["synthetic"] is True


def test_configured_farm_with_empty_dataset_returns_empty_observation_page(tmp_path):
    storage_root = tmp_path / "storage"
    write_base_source(storage_root, [])
    app = make_test_app(storage_root)

    with TestClient(app) as client:
        farms = client.get("/api/v1/farms")
        observations = client.get(
            "/api/v1/farms/SYN-FARM-001/observations",
            params={"flock_id": "SYN-LAYER-001", "source_id": "synthetic-base"},
        )

    assert farms.status_code == 200
    assert farms.json()["farms"][0]["observation_count"] == 0
    assert observations.status_code == 200
    assert observations.json()["total_count"] == 0
    assert observations.json()["observations"] == []


def test_invalid_base_observation_fails_closed(tmp_path):
    storage_root = tmp_path / "storage"
    write_base_source(
        storage_root,
        [
            make_row(
                farm_id="SYN-FARM-001",
                flock_id="SYN-LAYER-001",
                record_id="SYN-LAYER-0001",
                activity_level="1.5",
            )
        ],
    )
    app = make_test_app(storage_root)

    with TestClient(app) as client:
        response = client.get("/api/v1/farms")

    assert response.status_code == 503
    assert response.json()["detail"] == "Farm observation data is unavailable"


def test_unknown_source_and_source_from_another_flock_are_distinguished(tmp_path):
    app = make_test_app(tmp_path / "storage")

    with TestClient(app) as client:
        assert upload(client, [make_row()]).status_code == 201
        assert upload(
            client,
            [
                make_row(
                    record_id="OBS-OTHER",
                    farm_id="FARM-002",
                    flock_id="FLOCK-002",
                )
            ],
        ).status_code == 201
        flock_sources = client.get("/api/v1/farms/FARM-001/flocks").json()["flocks"][0][
            "sources"
        ]
        other_sources = client.get("/api/v1/farms/FARM-002/flocks").json()["flocks"][0][
            "sources"
        ]
        unknown = client.get(
            "/api/v1/farms/FARM-001/observations",
            params={"flock_id": "FLOCK-001", "source_id": "synthetic-base"},
        )
        mismatch = client.get(
            "/api/v1/farms/FARM-001/observations",
            params={
                "flock_id": "FLOCK-001",
                "source_id": other_sources[0]["source_id"],
            },
        )

    assert flock_sources[0]["source_id"] != other_sources[0]["source_id"]
    assert unknown.status_code == 404
    assert unknown.json()["detail"] == "Observation source was not found"
    assert mismatch.status_code == 422
