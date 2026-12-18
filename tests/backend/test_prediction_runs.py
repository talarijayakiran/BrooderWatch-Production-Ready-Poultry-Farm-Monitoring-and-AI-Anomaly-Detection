from datetime import datetime, timedelta, timezone
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from backend.app.services.anomaly_detection import ModelBundle, load_model_bundle
from backend.app.services.csv_ingestion import persist_ingestion, validate_csv
from backend.app.services.farm_configuration import (
    ConfigurationError,
    FarmConfigurationStore,
)
from backend.app.services.observations import ObservationReader
from backend.app.services.prediction_runs import (
    PredictionModelUnavailable,
    PredictionResultsUnavailable,
    PredictionRunConflict,
    PredictionRunUnavailable,
    PredictionRunService,
)
from backend.app.services.storage import LocalFileStorage
from tests.backend.test_observations import make_csv, make_row


class RecordingPipeline:
    def __init__(self):
        self.matrix = None

    def predict(self, matrix):
        self.matrix = matrix.copy()
        return np.ones(len(matrix), dtype=int)

    def decision_function(self, matrix):
        return np.linspace(0.5, -0.5, len(matrix))


def bundle_for(pipeline=None):
    return ModelBundle(
        pipeline=pipeline or RecordingPipeline(),
        metadata={"model_version": "0.1.0"},
    )


def timestamp(index):
    value = datetime(2025, 5, 1, 9, tzinfo=timezone.utc) + timedelta(days=index)
    return value.isoformat()


def make_rows(count, *, start=0, record_prefix="OBS", farm_id="FARM-001", flock_id="FLOCK-001"):
    return [
        make_row(
            record_id=f"{record_prefix}-{index:04d}",
            farm_id=farm_id,
            flock_id=flock_id,
            recorded_at=timestamp(start + index),
            live_birds=str(1000 + start + index),
            mortality_count="2",
            sick_bird_count="3",
        )
        for index in range(count)
    ]


def persist_batch(storage, rows):
    content = make_csv(rows)
    validation = validate_csv(content)
    assert validation.is_valid
    result = persist_ingestion(storage, "observations.csv", content, validation)
    return result["metadata"]["ingestion_id"]


def write_config(storage_root, *, farm_id="FARM-001", flock_id="FLOCK-001", **changes):
    provenance = {
        "kind": "operator_verified",
        "verified_by_user_id": "operator-test-user",
        "verified_at": "2026-12-18T10:00:00Z",
    }
    farm = {"farm_id": farm_id, "timezone": "Asia/Kolkata", "provenance": provenance}
    flock = {
        "farm_id": farm_id,
        "flock_id": flock_id,
        "flock_type": "layer",
        "placement_date": "2025-01-01",
        "provenance": provenance,
    }
    farm.update(changes.get("farm", {}))
    flock.update(changes.get("flock", {}))
    farm_path = storage_root / "configs" / "farms" / f"{farm_id}.json"
    flock_path = storage_root / "configs" / "flocks" / farm_id / f"{flock_id}.json"
    farm_path.parent.mkdir(parents=True, exist_ok=True)
    flock_path.parent.mkdir(parents=True, exist_ok=True)
    farm_path.write_text(json.dumps(farm), encoding="utf-8")
    flock_path.write_text(json.dumps(flock), encoding="utf-8")
    return farm_path, flock_path


def make_service(storage_root, *, model_provider=None, pipeline=None):
    storage = LocalFileStorage(storage_root)
    storage.ensure_directories()
    reader = ObservationReader(storage_root)
    provider = model_provider or (lambda: bundle_for(pipeline))
    return PredictionRunService(
        storage,
        reader,
        FarmConfigurationStore(storage),
        provider,
    )


def start(service, reader, ingestion_id, *, key="request-1", user="user-1"):
    target = reader.read_ingestion_batch(ingestion_id)
    return service.start_run(
        ingestion_id=ingestion_id,
        target_records=target,
        requested_by_user_id=user,
        idempotency_key=key,
    )


def test_config_store_loads_verified_configs_and_asia_kolkata(tmp_path):
    write_config(tmp_path)
    store = FarmConfigurationStore(LocalFileStorage(tmp_path))

    farm, flock = store.load("FARM-001", "FLOCK-001")

    assert farm.timezone == "Asia/Kolkata"
    assert flock.placement_date.isoformat() == "2025-01-01"
    assert flock.provenance.kind == "operator_verified"


@pytest.mark.parametrize(
    "mutation",
    [
        "missing_farm",
        "missing_flock",
        "malformed_json",
        "invalid_farm_id_type",
        "invalid_timezone",
        "invalid_placement_date",
        "invalid_flock_type",
        "invalid_provenance",
        "invalid_provenance_type",
        "farm_mismatch",
        "flock_mismatch",
        "flock_id_mismatch",
    ],
)
def test_config_store_rejects_missing_or_invalid_configs(tmp_path, mutation):
    farm_path, flock_path = write_config(tmp_path)
    if mutation == "missing_farm":
        farm_path.unlink()
    elif mutation == "missing_flock":
        flock_path.unlink()
    elif mutation == "malformed_json":
        farm_path.write_text("{invalid", encoding="utf-8")
    elif mutation == "invalid_farm_id_type":
        value = json.loads(farm_path.read_text(encoding="utf-8"))
        value["farm_id"] = 123
        farm_path.write_text(json.dumps(value), encoding="utf-8")
    elif mutation == "invalid_timezone":
        value = json.loads(farm_path.read_text(encoding="utf-8"))
        value["timezone"] = "Mars/Olympus_Mons"
        farm_path.write_text(json.dumps(value), encoding="utf-8")
    elif mutation == "invalid_placement_date":
        value = json.loads(flock_path.read_text(encoding="utf-8"))
        value["placement_date"] = "2025-1-01"
        flock_path.write_text(json.dumps(value), encoding="utf-8")
    elif mutation == "invalid_flock_type":
        value = json.loads(flock_path.read_text(encoding="utf-8"))
        value["flock_type"] = "turkey"
        flock_path.write_text(json.dumps(value), encoding="utf-8")
    elif mutation == "invalid_provenance":
        value = json.loads(flock_path.read_text(encoding="utf-8"))
        value["provenance"]["kind"] = "csv"
        flock_path.write_text(json.dumps(value), encoding="utf-8")
    elif mutation == "invalid_provenance_type":
        value = json.loads(flock_path.read_text(encoding="utf-8"))
        value["provenance"]["verified_at"] = 1_766_000_000
        flock_path.write_text(json.dumps(value), encoding="utf-8")
    elif mutation == "farm_mismatch":
        value = json.loads(farm_path.read_text(encoding="utf-8"))
        value["farm_id"] = "OTHER-FARM"
        farm_path.write_text(json.dumps(value), encoding="utf-8")
    elif mutation == "flock_mismatch":
        value = json.loads(flock_path.read_text(encoding="utf-8"))
        value["farm_id"] = "OTHER-FARM"
        flock_path.write_text(json.dumps(value), encoding="utf-8")
    elif mutation == "flock_id_mismatch":
        value = json.loads(flock_path.read_text(encoding="utf-8"))
        value["flock_id"] = "OTHER-FLOCK"
        flock_path.write_text(json.dumps(value), encoding="utf-8")

    with pytest.raises(ConfigurationError):
        FarmConfigurationStore(LocalFileStorage(tmp_path)).load("FARM-001", "FLOCK-001")


def test_config_store_rejects_path_traversal_and_extra_fields(tmp_path):
    write_config(tmp_path)
    store = FarmConfigurationStore(LocalFileStorage(tmp_path))

    with pytest.raises(ConfigurationError):
        store.load("../outside", "FLOCK-001")
    farm_path = tmp_path / "configs" / "farms" / "FARM-001.json"
    value = json.loads(farm_path.read_text(encoding="utf-8"))
    value["unexpected"] = "not allowed"
    farm_path.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(ConfigurationError):
        store.load("FARM-001", "FLOCK-001")


@pytest.mark.parametrize("farm_id,flock_id", [("../outside", "FLOCK-001"), ("FARM/001", "FLOCK-001"), ("FARM-001", "../outside")])
def test_config_store_rejects_invalid_identifiers_before_file_access(tmp_path, farm_id, flock_id):
    store = FarmConfigurationStore(LocalFileStorage(tmp_path))

    with pytest.raises(ConfigurationError):
        store.load(farm_id, flock_id)


def _create_symlink_or_skip(link: Path, target: Path, *, target_is_directory: bool = False) -> None:
    try:
        link.symlink_to(target, target_is_directory=target_is_directory)
    except (OSError, NotImplementedError) as exc:
        pytest.skip(f"This platform does not permit creating the required symlink: {type(exc).__name__}")


def test_config_store_rejects_candidate_file_symlink_escape(tmp_path):
    storage_root = tmp_path / "storage"
    farm_path, _ = write_config(storage_root)
    external_farm_path = tmp_path / "external-farm.json"
    external_farm_path.write_bytes(farm_path.read_bytes())
    farm_path.unlink()
    _create_symlink_or_skip(farm_path, external_farm_path)

    with pytest.raises(ConfigurationError):
        FarmConfigurationStore(LocalFileStorage(storage_root)).load("FARM-001", "FLOCK-001")


def test_config_store_rejects_configuration_root_symlink_escape(tmp_path):
    storage_root = tmp_path / "storage"
    storage_root.mkdir()
    external_config_root = tmp_path / "external-configs"
    write_config(external_config_root)
    _create_symlink_or_skip(
        storage_root / "configs",
        external_config_root,
        target_is_directory=True,
    )

    with pytest.raises(ConfigurationError):
        FarmConfigurationStore(LocalFileStorage(storage_root)).load("FARM-001", "FLOCK-001")


def test_config_store_reports_missing_configuration_directory(tmp_path):
    store = FarmConfigurationStore(LocalFileStorage(tmp_path / "storage"))

    with pytest.raises(ConfigurationError):
        store.load("FARM-001", "FLOCK-001")


def test_broiler_configuration_remains_valid_for_farm_registration(tmp_path):
    write_config(tmp_path, flock={"flock_type": "broiler"})

    _, flock = FarmConfigurationStore(LocalFileStorage(tmp_path)).load("FARM-001", "FLOCK-001")

    assert flock.flock_type == "broiler"


def test_run_uses_history_and_persists_predictions_for_target_only(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    history_id = persist_batch(storage, make_rows(9, record_prefix="HISTORY"))
    target_id = persist_batch(storage, make_rows(2, start=9, record_prefix="TARGET"))
    write_config(tmp_path)
    pipeline = RecordingPipeline()
    service = make_service(tmp_path, pipeline=pipeline)
    reader = ObservationReader(tmp_path)

    result = start(service, reader, target_id)
    predictions = service.get_predictions(result.run.run_id)

    assert result.run.status == "completed"
    assert result.run.model_version == "0.1.0"
    assert result.run.feature_contract_version == "1.0"
    assert result.run.history_observation_count == 9
    assert result.run.history_source_ids == [f"ingestion:{history_id}"]
    assert predictions.prediction_count == 2
    assert [item.record_id for item in predictions.predictions] == [
        "TARGET-0000",
        "TARGET-0001",
    ]
    assert not any(item.record_id.startswith("HISTORY") for item in predictions.predictions)
    assert pipeline.matrix is not None
    assert pipeline.matrix.iloc[-1]["live_birds_lag_1"] == 1009
    assert pipeline.matrix.iloc[-1]["eggs_per_live_bird"] == pytest.approx(870 / 1010)
    assert pipeline.matrix.iloc[-1]["broken_egg_ratio"] == pytest.approx(8 / 870)
    assert pipeline.matrix.iloc[-1]["dirty_egg_ratio"] == pytest.approx(14 / 870)


def test_exact_duplicate_history_is_excluded_and_target_predictions_are_preserved(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    repeated_rows = make_rows(8, record_prefix="REUSED")
    persist_batch(storage, repeated_rows)
    target_id = persist_batch(storage, repeated_rows)
    write_config(tmp_path)
    pipeline = RecordingPipeline()
    service = make_service(tmp_path, pipeline=pipeline)
    reader = ObservationReader(tmp_path)
    target_ids = [record.record_id for record in reader.read_ingestion_batch(target_id)]

    result = start(service, reader, target_id)

    predictions = service.get_predictions(result.run.run_id).predictions
    assert result.run.status == "completed"
    assert result.run.history_observation_count == 0
    assert pipeline.matrix is not None and len(pipeline.matrix) == len(target_ids)
    assert [prediction.record_id for prediction in predictions] == target_ids
    assert len(predictions) == len(target_ids)


def test_conflicting_history_record_id_fails_safely(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    history_rows = make_rows(8, record_prefix="REUSED")
    persist_batch(storage, history_rows)
    conflicting_target = [dict(row) for row in history_rows]
    conflicting_target[0]["mortality_count"] = "9"
    target_id = persist_batch(storage, conflicting_target)
    write_config(tmp_path)
    pipeline = RecordingPipeline()
    service = make_service(tmp_path, pipeline=pipeline)
    reader = ObservationReader(tmp_path)

    result = start(service, reader, target_id)

    assert result.run.status == "failed"
    assert result.run.failure["code"] == "invalid_feature_input"
    assert pipeline.matrix is None
    with pytest.raises(PredictionResultsUnavailable):
        service.get_predictions(result.run.run_id)


def test_broiler_prediction_fails_before_feature_engineering_and_inference(tmp_path, monkeypatch):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    target_id = persist_batch(storage, make_rows(8, record_prefix="BROILER"))
    write_config(tmp_path, flock={"flock_type": "broiler"})
    reader = ObservationReader(tmp_path)

    def unexpected_feature_engineering(*args, **kwargs):
        raise AssertionError("feature engineering must not run for broiler predictions")

    def unexpected_model_provider():
        raise AssertionError("inference must not run for broiler predictions")

    monkeypatch.setattr(
        "backend.app.services.prediction_runs.engineer_features",
        unexpected_feature_engineering,
    )
    service = make_service(tmp_path, model_provider=unexpected_model_provider)
    result = start(service, reader, target_id)

    assert result.run.status == "failed"
    assert result.run.failure == {
        "code": "unsupported_flock_type",
        "message": "The current anomaly prediction model supports layer flocks only.",
    }
    run_dir = tmp_path / "processed" / "prediction_runs" / result.run.run_id
    assert not (run_dir / "predictions.json").exists()
    assert service.get_run(result.run.run_id).status == "failed"


def test_run_persistence_uses_atomic_writes_and_completes_metadata_last(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    target_id = persist_batch(storage, make_rows(8, record_prefix="TARGET"))
    write_config(tmp_path)
    service = make_service(tmp_path)
    reader = ObservationReader(tmp_path)
    original_atomic_write = service.storage.atomic_write_bytes
    writes = []

    def record_atomic_write(area, relative_path, content):
        writes.append((str(relative_path), json.loads(content) if str(relative_path).endswith(".json") else None))
        return original_atomic_write(area, relative_path, content)

    service.storage.atomic_write_bytes = record_atomic_write
    result = start(service, reader, target_id)

    assert result.run.status == "completed"
    assert writes[-1][1]["status"] == "completed"
    assert ["predictions.json" in path for path, _ in writes].count(True) == 1
    assert all(path.startswith(f"prediction_runs/{result.run.run_id}/") for path, _ in writes)


@pytest.mark.parametrize(
    "corruption",
    [
        "incorrect_timestamp",
        "incorrect_record_id",
        "incorrect_farm",
        "incorrect_flock",
        "duplicate_record",
        "missing_prediction",
        "extra_prediction",
        "invalid_label",
        "inconsistent_label",
        "nan_score",
        "positive_infinity_score",
        "negative_infinity_score",
        "missing_model_version",
        "incorrect_artifact_run_id",
        "missing_artifact_run_id",
        "incorrect_artifact_count",
        "missing_artifact_predictions",
        "malformed_json",
    ],
)
def test_corrupt_prediction_artifacts_fail_closed(tmp_path, corruption):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    target_id = persist_batch(storage, make_rows(8, record_prefix="TARGET"))
    write_config(tmp_path)
    reader = ObservationReader(tmp_path)
    service = make_service(tmp_path)
    result = start(service, reader, target_id)
    artifact_path = (
        tmp_path
        / "processed"
        / "prediction_runs"
        / result.run.run_id
        / "predictions.json"
    )
    artifact = json.loads(artifact_path.read_text(encoding="utf-8"))
    predictions = artifact["predictions"]

    if corruption == "malformed_json":
        artifact_path.write_text("{malformed", encoding="utf-8")
    else:
        if corruption == "incorrect_artifact_run_id":
            artifact["run_id"] = "another-run"
        elif corruption == "missing_artifact_run_id":
            artifact.pop("run_id")
        elif corruption == "incorrect_artifact_count":
            artifact["prediction_count"] += 1
        elif corruption == "missing_artifact_predictions":
            artifact.pop("predictions")
        elif corruption == "incorrect_timestamp":
            predictions[0]["recorded_at"] = "2030-01-01T00:00:00Z"
        elif corruption == "incorrect_record_id":
            predictions[0]["record_id"] = "NOT-IN-TARGET"
        elif corruption == "incorrect_farm":
            predictions[0]["farm_id"] = "FARM-002"
        elif corruption == "incorrect_flock":
            predictions[0]["flock_id"] = "FLOCK-002"
        elif corruption == "duplicate_record":
            predictions[1] = predictions[0].copy()
        elif corruption == "missing_prediction":
            predictions.pop()
        elif corruption == "extra_prediction":
            extra = predictions[-1].copy()
            extra["record_id"] = "EXTRA-RECORD"
            predictions.append(extra)
        elif corruption == "invalid_label":
            predictions[0]["anomaly_label"] = "uncertain"
        elif corruption == "inconsistent_label":
            predictions[0]["is_anomaly"] = True
        elif corruption in {"nan_score", "positive_infinity_score", "negative_infinity_score"}:
            score = {
                "nan_score": float("nan"),
                "positive_infinity_score": float("inf"),
                "negative_infinity_score": float("-inf"),
            }[corruption]
            predictions[0]["anomaly_score"] = score
        elif corruption == "missing_model_version":
            predictions[0].pop("model_version")
        artifact_path.write_text(json.dumps(artifact), encoding="utf-8")

    with pytest.raises(PredictionRunUnavailable):
        service.get_predictions(result.run.run_id)


def test_run_reuses_the_existing_isolation_forest_artifact(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    target_id = persist_batch(storage, make_rows(8, record_prefix="TARGET"))
    write_config(tmp_path)
    reader = ObservationReader(tmp_path)
    project_root = Path(__file__).resolve().parents[2]
    existing_bundle = load_model_bundle(project_root / "models" / "isolation_forest.joblib")
    service = make_service(tmp_path, model_provider=lambda: existing_bundle)

    result = start(service, reader, target_id)
    predictions = service.get_predictions(result.run.run_id)

    assert result.run.status == "completed"
    assert result.run.model_version == existing_bundle.metadata["model_version"]
    assert predictions.prediction_count == 8
    assert all(item.model_version == result.run.model_version for item in predictions.predictions)


def test_history_over_200_and_synthetic_base_are_handled_without_pagination(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    history_id = persist_batch(storage, make_rows(211, record_prefix="HISTORY"))
    target_id = persist_batch(storage, make_rows(1, start=211, record_prefix="TARGET"))
    (tmp_path / "raw").mkdir()
    (tmp_path / "raw" / "layer_observations.csv").write_text("not consulted", encoding="utf-8")
    write_config(tmp_path)
    service = make_service(tmp_path)
    reader = ObservationReader(tmp_path)

    result = start(service, reader, target_id)

    assert result.run.status == "completed"
    assert result.run.history_observation_count == 211
    assert result.run.history_source_ids == [f"ingestion:{history_id}"]


def test_target_batch_over_200_produces_one_prediction_per_target_record(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    target_id = persist_batch(storage, make_rows(205, record_prefix="TARGET"))
    write_config(tmp_path)
    reader = ObservationReader(tmp_path)
    service = make_service(tmp_path)

    result = start(service, reader, target_id)
    predictions = service.get_predictions(result.run.run_id)

    assert result.run.status == "completed"
    assert result.run.target_record_count == 205
    assert result.run.prediction_count == 205
    assert predictions.prediction_count == 205


def test_utc_order_and_farm_local_date_are_preserved_across_offsets(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    history_rows = make_rows(7, record_prefix="HISTORY")
    history_rows[0]["recorded_at"] = "2025-05-01T10:00:00+01:00"
    history_id = persist_batch(storage, history_rows)
    target_row = make_row(
        record_id="TARGET-0000",
        recorded_at="2025-05-08T18:30:00+00:00",
        live_birds="2000",
    )
    target_id = persist_batch(storage, [target_row])
    write_config(tmp_path)
    pipeline = RecordingPipeline()
    reader = ObservationReader(tmp_path)
    service = make_service(tmp_path, pipeline=pipeline)

    result = start(service, reader, target_id)

    assert result.run.status == "completed"
    assert result.run.history_source_ids == [f"ingestion:{history_id}"]
    assert pipeline.matrix.iloc[-1]["live_birds_lag_1"] == 1006
    assert pipeline.matrix.iloc[-1]["flock_age_days"] == 128


def test_history_excludes_other_farms_flows_and_rejected_batches(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    same_flock_id = persist_batch(storage, make_rows(8, record_prefix="HISTORY"))
    persist_batch(storage, make_rows(8, start=1, record_prefix="OTHER-FLOCK", flock_id="FLOCK-002"))
    persist_batch(storage, make_rows(8, start=2, record_prefix="OTHER-FARM", farm_id="FARM-002"))
    rejected = validate_csv(make_csv([make_row(record_id="REJECTED", mortality_count="-1")]))
    persist_ingestion(storage, "bad.csv", make_csv([make_row(record_id="REJECTED", mortality_count="-1")]), rejected)
    target_id = persist_batch(storage, make_rows(1, start=8, record_prefix="TARGET"))
    write_config(tmp_path)
    service = make_service(tmp_path)
    reader = ObservationReader(tmp_path)

    result = start(service, reader, target_id)

    assert result.run.status == "completed"
    assert result.run.history_observation_count == 8
    assert result.run.history_source_ids == [f"ingestion:{same_flock_id}"]


def test_duplicate_ids_and_utc_timestamps_across_batches_fail_closed(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    historical = make_rows(8, record_prefix="HISTORY")
    history_id = persist_batch(storage, historical)
    duplicate_id_target = persist_batch(
        storage,
        [make_row(record_id="HISTORY-0007", recorded_at=timestamp(9))],
    )
    write_config(tmp_path)
    service = make_service(tmp_path)
    reader = ObservationReader(tmp_path)

    duplicate_id_result = start(service, reader, duplicate_id_target, key="duplicate-id")
    assert duplicate_id_result.run.status == "failed"
    assert duplicate_id_result.run.failure["code"] == "invalid_feature_input"
    with pytest.raises(PredictionResultsUnavailable):
        service.get_predictions(duplicate_id_result.run.run_id)

    same_instant = make_row(
        record_id="TARGET-SAME-INSTANT",
        recorded_at="2025-05-08T14:30:00+05:30",
    )
    same_time_target = persist_batch(storage, [same_instant])
    same_time_result = start(service, reader, same_time_target, key="duplicate-time")
    assert same_time_result.run.status == "failed"
    assert same_time_result.run.failure["code"] == "invalid_feature_input"


def test_missing_config_and_model_fail_run_without_predictions(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    target_id = persist_batch(storage, make_rows(8, record_prefix="TARGET"))
    reader = ObservationReader(tmp_path)
    service = make_service(tmp_path)

    missing_config = start(service, reader, target_id, key="missing-config")
    assert missing_config.run.status == "failed"
    assert missing_config.run.failure["code"] == "configuration_invalid"
    assert missing_config.run.model_version == "0.1.0"
    assert missing_config.run.feature_contract_version == "1.0"

    write_config(tmp_path)
    same_key_retry = start(service, reader, target_id, key="missing-config")
    assert same_key_retry.run.run_id == missing_config.run.run_id
    assert same_key_retry.run.status == "failed"
    intentional_retry = start(service, reader, target_id, key="config-fixed")
    assert intentional_retry.run.status == "completed"
    assert intentional_retry.run.run_id != missing_config.run.run_id

    no_model_service = make_service(
        tmp_path,
        model_provider=lambda: (_ for _ in ()).throw(PredictionModelUnavailable()),
    )
    no_model = start(no_model_service, reader, target_id, key="missing-model")
    assert no_model.run.status == "failed"
    assert no_model.run.failure["code"] == "model_unavailable"


def test_insufficient_warmup_and_inference_errors_fail_without_fabricated_rows(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    short_target_id = persist_batch(storage, make_rows(7, record_prefix="SHORT"))
    write_config(tmp_path)
    reader = ObservationReader(tmp_path)
    short_pipeline = RecordingPipeline()
    short_service = make_service(tmp_path, pipeline=short_pipeline)

    short_run = start(short_service, reader, short_target_id, key="short-history")
    assert short_run.run.status == "failed"
    assert short_run.run.failure["code"] == "invalid_feature_input"
    assert short_pipeline.matrix is None

    class FailingPipeline:
        def predict(self, matrix):
            raise RuntimeError("private model detail")

        def decision_function(self, matrix):
            raise AssertionError("decision_function must not run after predict fails")

    full_target_id = persist_batch(storage, make_rows(8, start=10, record_prefix="FULL"))
    failing_service = make_service(tmp_path, pipeline=FailingPipeline())
    failed_inference = start(failing_service, reader, full_target_id, key="inference-error")
    assert failed_inference.run.status == "failed"
    assert failed_inference.run.failure["code"] == "processing_failed"
    assert "private model detail" not in json.dumps(failed_inference.run.failure)
    with pytest.raises(PredictionResultsUnavailable):
        failing_service.get_predictions(failed_inference.run.run_id)


def test_prediction_artifact_write_before_completion_failure_is_not_exposed(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    target_id = persist_batch(storage, make_rows(8, record_prefix="TARGET"))
    write_config(tmp_path)
    service = make_service(tmp_path)
    reader = ObservationReader(tmp_path)
    original_atomic_write = service.storage.atomic_write_bytes

    def fail_completed_metadata(area, relative_path, content):
        if str(relative_path).endswith("metadata.json"):
            value = json.loads(content)
            if value.get("status") == "completed":
                raise OSError("simulated completion metadata failure")
        return original_atomic_write(area, relative_path, content)

    service.storage.atomic_write_bytes = fail_completed_metadata
    result = start(service, reader, target_id)

    assert result.run.status == "failed"
    assert result.run.failure["code"] == "processing_failed"
    predictions_path = (
        tmp_path / "processed" / "prediction_runs" / result.run.run_id / "predictions.json"
    )
    assert predictions_path.is_file()
    with pytest.raises(PredictionResultsUnavailable):
        service.get_predictions(result.run.run_id)


def test_idempotency_conflicts_retries_and_completed_runs_are_immutable(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    first_id = persist_batch(storage, make_rows(8, record_prefix="FIRST"))
    second_id = persist_batch(storage, make_rows(8, start=10, record_prefix="SECOND"))
    write_config(tmp_path)
    reader = ObservationReader(tmp_path)
    service = make_service(tmp_path)

    first = start(service, reader, first_id, key="same-key")
    duplicate = start(service, reader, first_id, key="same-key")
    assert duplicate.created is False
    assert duplicate.run.run_id == first.run.run_id
    other_user_same_key = start(
        service,
        reader,
        first_id,
        key="same-key",
        user="user-2",
    )
    assert other_user_same_key.created is True
    assert other_user_same_key.run.run_id != first.run.run_id
    with pytest.raises(PredictionRunConflict):
        start(service, reader, second_id, key="same-key")

    new_run = start(service, reader, first_id, key="retry-key")
    assert new_run.created is True
    assert new_run.run.run_id != first.run.run_id
    assert service.get_run(first.run.run_id).status == "completed"


def test_recovery_marks_only_interrupted_runs_failed(tmp_path):
    storage = LocalFileStorage(tmp_path)
    storage.ensure_directories()
    target_id = persist_batch(storage, make_rows(8, record_prefix="TARGET"))
    write_config(tmp_path)
    reader = ObservationReader(tmp_path)
    service = make_service(tmp_path)
    pending = start(service, reader, target_id)
    completed = start(service, reader, target_id, key="completed-run")
    metadata_path = tmp_path / "processed" / "prediction_runs" / pending.run.run_id / "metadata.json"
    data = json.loads(metadata_path.read_text(encoding="utf-8"))
    data["status"] = "running"
    data["completed_at"] = None
    metadata_path.write_text(json.dumps(data), encoding="utf-8")

    assert service.recover_incomplete_runs() == 1
    recovered = service.get_run(pending.run.run_id)
    assert recovered.status == "failed"
    assert recovered.failure["code"] == "interrupted"
    assert service.get_run(completed.run.run_id).status == "completed"
