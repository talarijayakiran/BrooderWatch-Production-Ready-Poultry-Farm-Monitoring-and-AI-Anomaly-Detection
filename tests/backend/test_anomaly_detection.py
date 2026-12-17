import json
from pathlib import Path
import shutil

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient as _RawTestClient

from backend.app.core.config import Settings
from backend.app.main import create_app
from tests.backend._auth_helpers import TEST_JWT_SECRET, authenticated_client


def TestClient(app, **kwargs):
    if kwargs:
        return _RawTestClient(app, **kwargs)
    return authenticated_client(app)
from backend.app.services.anomaly_detection import (
    EXPECTED_FEATURE_ARTIFACT_COLUMNS,
    FEATURE_COLUMNS,
    LABEL_COLUMNS,
    MINIMUM_NORMAL_TRAINING_ROWS,
    METADATA_COLUMNS,
    MODEL_CONFIGURATION,
    ModelArtifactError,
    _build_evaluation_report,
    load_model_bundle,
    predict_anomalies,
    train_and_evaluate,
    validate_feature_frame,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SOURCE_FEATURES = PROJECT_ROOT / "data" / "processed" / "processed_features.csv"
SOURCE_LABELS = PROJECT_ROOT / "data" / "labels" / "scenario_labels.csv"


def create_inputs(root: Path) -> tuple[Path, Path]:
    data_root = root / "data"
    feature_path = data_root / "processed" / "processed_features.csv"
    labels_path = data_root / "labels" / "scenario_labels.csv"
    feature_path.parent.mkdir(parents=True, exist_ok=True)
    labels_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SOURCE_FEATURES, feature_path)
    shutil.copyfile(SOURCE_LABELS, labels_path)
    return feature_path, labels_path


@pytest.fixture(scope="session")
def trained_model(tmp_path_factory):
    root = tmp_path_factory.mktemp("trained-model")
    feature_path, labels_path = create_inputs(root)
    model_path = root / "models" / "isolation_forest.joblib"
    evaluation_dir = root / "evaluation"
    outputs = train_and_evaluate(feature_path, labels_path, model_path, evaluation_dir)
    return {
        "root": root,
        "feature_path": feature_path,
        "labels_path": labels_path,
        **outputs,
    }


def read_features(path: Path) -> pd.DataFrame:
    return pd.read_csv(
        path,
        dtype={column: str for column in METADATA_COLUMNS},
        keep_default_na=False,
    )


def test_feature_contract_uses_exact_72_ordered_numeric_features_only(trained_model):
    features = read_features(trained_model["feature_path"])
    validated = validate_feature_frame(features)

    assert len(FEATURE_COLUMNS) == 72
    assert tuple(validated.columns) == EXPECTED_FEATURE_ARTIFACT_COLUMNS
    assert tuple(validated.loc[:, FEATURE_COLUMNS].columns) == FEATURE_COLUMNS
    assert set(METADATA_COLUMNS).isdisjoint(FEATURE_COLUMNS)
    assert all(
        pd.api.types.is_numeric_dtype(validated[column]) for column in FEATURE_COLUMNS
    )
    assert not set(
        ("scenario_id", "ground_truth", "scenario_category", "scenario_window_id")
    ).intersection(FEATURE_COLUMNS)


def test_missing_extra_nonnumeric_and_infinite_features_are_rejected(trained_model):
    features = read_features(trained_model["feature_path"])

    with pytest.raises(ValueError, match="ordered metadata and feature contract"):
        validate_feature_frame(features.drop(columns=[FEATURE_COLUMNS[0]]))

    with pytest.raises(ValueError, match="ordered metadata and feature contract"):
        validate_feature_frame(features.assign(scenario_id="A"))

    nonnumeric = features.copy()
    nonnumeric[FEATURE_COLUMNS[0]] = nonnumeric[FEATURE_COLUMNS[0]].astype(str)
    nonnumeric.loc[10, FEATURE_COLUMNS[0]] = "not-numeric"
    with pytest.raises(ValueError, match="must be numeric"):
        validate_feature_frame(nonnumeric)

    infinite = features.copy()
    infinite[FEATURE_COLUMNS[0]] = infinite[FEATURE_COLUMNS[0]].astype(str)
    infinite.loc[10, FEATURE_COLUMNS[0]] = "inf"
    with pytest.raises(ValueError, match="infinite"):
        validate_feature_frame(infinite)

    naive_timestamp = features.copy()
    naive_timestamp.loc[0, "recorded_at"] = "2025-05-01T09:00:00"
    with pytest.raises(ValueError, match="offset-aware"):
        validate_feature_frame(naive_timestamp)

    blank_metadata = features.copy()
    blank_metadata.loc[0, "farm_id"] = ""
    with pytest.raises(ValueError, match="metadata contains blank"):
        validate_feature_frame(blank_metadata)


def test_entirely_missing_contracted_feature_is_rejected(trained_model):
    features = read_features(trained_model["feature_path"])
    features[FEATURE_COLUMNS[0]] = features[FEATURE_COLUMNS[0]].astype(str)
    features.loc[:, FEATURE_COLUMNS[0]] = ""

    with pytest.raises(ValueError, match="entirely missing"):
        validate_feature_frame(features)

    duplicate_id = read_features(trained_model["feature_path"])
    duplicate_id.loc[1, "record_id"] = duplicate_id.loc[0, "record_id"]
    with pytest.raises(ValueError, match="non-empty and unique"):
        validate_feature_frame(duplicate_id)


def test_chronological_split_and_training_cohort_are_exact(trained_model):
    report = json.loads(trained_model["evaluation"].read_text(encoding="utf-8"))
    training = report["dataset"]["training_period"]
    holdout = report["holdout"]

    assert report["dataset"]["observation_count"] == 215
    assert training["observation_count"] == 150
    assert training["normal_training_count"] == 122
    assert training["start"] == "2025-05-01T09:00:00+00:00"
    assert training["end"] == "2025-09-27T09:00:00+00:00"
    assert report["dataset"]["holdout_period"]["observation_count"] == 65
    assert report["dataset"]["holdout_period"]["date_range"] == {
        "start": "2025-09-28T09:00:00+00:00",
        "end": "2025-12-01T09:00:00+00:00",
    }
    assert holdout["normal_observations"] == 58
    assert holdout["abnormal_observations"] == 7
    assert training["abnormal_training_period_count"] == 28
    assert report["protocol"]["holdout_labels_used_for_model_or_threshold_selection"] is False
    assert "label-assisted" in report["protocol"]["labels_used_for_training"]
    assert report["model"]["configuration"] == MODEL_CONFIGURATION


def test_unsorted_input_is_sorted_chronologically_for_evaluation(tmp_path):
    feature_path, labels_path = create_inputs(tmp_path)
    features = read_features(feature_path).iloc[::-1]
    features.to_csv(feature_path, index=False, lineterminator="\n")

    outputs = train_and_evaluate(
        feature_path,
        labels_path,
        tmp_path / "model.joblib",
        tmp_path / "evaluation",
    )
    predictions = pd.read_csv(outputs["predictions"], dtype={"record_id": str})

    assert predictions["record_id"].iloc[0] == "SYN-LAYER-0151"
    assert predictions["record_id"].iloc[-1] == "SYN-LAYER-0215"
    assert "ground_truth" not in predictions.columns
    assert "scenario_id" not in predictions.columns


def test_only_training_period_normal_labels_select_the_fit_cohort(trained_model):
    bundle = load_model_bundle(trained_model["model"])
    features = read_features(trained_model["feature_path"])
    labels = pd.read_csv(
        trained_model["labels_path"],
        dtype=str,
        keep_default_na=False,
    )
    ordered = features.merge(labels, on="record_id", validate="one_to_one").sort_values(
        "recorded_at",
        kind="mergesort",
        ignore_index=True,
    )
    training_normal = ordered.iloc[:150].query("ground_truth == 'normal'")
    expected_medians = training_normal.loc[:, FEATURE_COLUMNS].apply(
        pd.to_numeric,
        errors="coerce",
    ).median()

    assert len(training_normal) == 122
    np.testing.assert_allclose(
        bundle.pipeline.named_steps["imputer"].statistics_,
        expected_medians.to_numpy(dtype=float),
    )
    assert bundle.metadata["training"]["normal_training_observation_count"] == 122


def test_holdout_labels_do_not_change_fitted_model(tmp_path):
    feature_path_a, labels_path_a = create_inputs(tmp_path / "first")
    feature_path_b, labels_path_b = create_inputs(tmp_path / "second")
    labels = pd.read_csv(labels_path_b, dtype=str, keep_default_na=False)
    holdout = labels.index[150:]
    labels.loc[holdout, "ground_truth"] = labels.loc[holdout, "ground_truth"].map(
        {"normal": "abnormal", "abnormal": "normal"}
    )
    labels.loc[holdout, "scenario_id"] = labels.loc[holdout, "scenario_id"].where(
        labels.loc[holdout, "scenario_id"].ne(""),
        "HOLDOUT-LABEL-ONLY",
    )
    labels.loc[holdout, "scenario_category"] = "label-only-test"
    labels.loc[holdout, "scenario_window_id"] = "label-only-test"
    labels.to_csv(labels_path_b, index=False, lineterminator="\n")

    model_a = train_and_evaluate(
        feature_path_a,
        labels_path_a,
        tmp_path / "first-model.joblib",
        tmp_path / "first-evaluation",
    )
    model_b = train_and_evaluate(
        feature_path_b,
        labels_path_b,
        tmp_path / "second-model.joblib",
        tmp_path / "second-evaluation",
    )
    bundle_a = load_model_bundle(model_a["model"])
    bundle_b = load_model_bundle(model_b["model"])
    full_features = validate_feature_frame(read_features(feature_path_a))

    np.testing.assert_allclose(
        bundle_a.pipeline.decision_function(full_features.loc[:, FEATURE_COLUMNS]),
        bundle_b.pipeline.decision_function(full_features.loc[:, FEATURE_COLUMNS]),
    )


def test_duplicate_and_unmatched_record_ids_are_rejected(tmp_path):
    feature_path, labels_path = create_inputs(tmp_path)
    labels = pd.read_csv(labels_path, dtype=str, keep_default_na=False)
    labels.loc[1, "record_id"] = labels.loc[0, "record_id"]
    labels.to_csv(labels_path, index=False, lineterminator="\n")

    with pytest.raises(ValueError, match="non-empty and unique"):
        train_and_evaluate(
            feature_path,
            labels_path,
            tmp_path / "model.joblib",
            tmp_path / "evaluation",
        )

    _, labels_path = create_inputs(tmp_path / "unmatched")
    unmatched_feature_path = tmp_path / "unmatched" / "data" / "processed" / "processed_features.csv"
    labels = pd.read_csv(labels_path, dtype=str, keep_default_na=False).iloc[:-1]
    labels.to_csv(labels_path, index=False, lineterminator="\n")
    with pytest.raises(ValueError, match="do not match exactly"):
        train_and_evaluate(
            unmatched_feature_path,
            labels_path,
            tmp_path / "unmatched-model.joblib",
            tmp_path / "unmatched-evaluation",
        )


def test_insufficient_normal_training_cohort_fails_without_fallback(tmp_path):
    feature_path, labels_path = create_inputs(tmp_path)
    labels = pd.read_csv(labels_path, dtype=str, keep_default_na=False)
    training_normal_indexes = labels.index[
        (labels.index < 150) & labels["ground_truth"].eq("normal")
    ]
    labels.loc[
        training_normal_indexes[MINIMUM_NORMAL_TRAINING_ROWS - 1 :],
        "ground_truth",
    ] = "abnormal"
    newly_abnormal = training_normal_indexes[MINIMUM_NORMAL_TRAINING_ROWS - 1 :]
    labels.loc[newly_abnormal, "scenario_id"] = "TRAIN-INSUFFICIENT"
    labels.loc[newly_abnormal, "scenario_category"] = "test"
    labels.loc[newly_abnormal, "scenario_window_id"] = "test"
    labels.to_csv(labels_path, index=False, lineterminator="\n")

    with pytest.raises(ValueError, match="Normal training cohort is too small"):
        train_and_evaluate(
            feature_path,
            labels_path,
            tmp_path / "model.joblib",
            tmp_path / "evaluation",
        )
    assert not (tmp_path / "model.joblib").exists()


def test_imputation_and_model_training_never_use_holdout_rows(tmp_path, trained_model):
    feature_path, labels_path = create_inputs(tmp_path)
    features = read_features(feature_path)
    features["ammonia_ppm"] = features["ammonia_ppm"].astype(str)
    features.loc[150:, "ammonia_ppm"] = "1000000"
    features.to_csv(feature_path, index=False, lineterminator="\n")
    outputs = train_and_evaluate(
        feature_path,
        labels_path,
        tmp_path / "model.joblib",
        tmp_path / "evaluation",
    )
    bundle = load_model_bundle(outputs["model"])
    baseline = load_model_bundle(trained_model["model"])

    np.testing.assert_allclose(
        bundle.pipeline.named_steps["imputer"].statistics_,
        baseline.pipeline.named_steps["imputer"].statistics_,
    )
    assert bundle.metadata["training"]["normal_training_observation_count"] == 122


def test_prediction_scores_direction_and_row_identity(trained_model):
    bundle = load_model_bundle(trained_model["model"])
    features = read_features(trained_model["feature_path"]).iloc[150:]
    predictions = predict_anomalies(bundle, features)
    decisions = bundle.pipeline.decision_function(features.loc[:, FEATURE_COLUMNS])

    assert [row["record_id"] for row in predictions] == features["record_id"].tolist()
    assert all(row["farm_id"] == "SYN-FARM-001" for row in predictions)
    assert all(row["flock_id"] == "SYN-LAYER-001" for row in predictions)
    assert all(
        row["recorded_at"] == timestamp
        for row, timestamp in zip(predictions, features["recorded_at"])
    )
    assert all(
        row["anomaly_score"] == pytest.approx(-decision)
        for row, decision in zip(predictions, decisions)
    )
    assert all(
        row["is_anomaly"] == (row["anomaly_score"] > 0)
        for row in predictions
    )
    assert all(row["anomaly_label"] in {"normal", "anomaly"} for row in predictions)
    assert all(np.isfinite(row["anomaly_score"]) for row in predictions)
    assert not (set(LABEL_COLUMNS) - {"record_id"}).intersection(
        {column for prediction in predictions for column in prediction}
    )
    json.dumps(predictions, allow_nan=False)


def test_model_artifact_load_and_predictions_are_reproducible(trained_model):
    first = load_model_bundle(trained_model["model"])
    second = load_model_bundle(trained_model["model"])
    features = read_features(trained_model["feature_path"])

    assert first.metadata == second.metadata
    assert predict_anomalies(first, features) == predict_anomalies(second, features)
    assert first.metadata["feature_columns"] == list(FEATURE_COLUMNS)
    assert first.metadata["threshold_behavior"]["anomaly_score_threshold"] == 0.0
    assert first.metadata["training"]["cutoff_recorded_at"] == "2025-09-27T09:00:00+00:00"


def test_missing_and_invalid_model_artifacts_are_handled(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_model_bundle(tmp_path / "missing.joblib")

    invalid_path = tmp_path / "invalid.joblib"
    invalid_path.write_bytes(b"not a joblib artifact")
    with pytest.raises(ModelArtifactError, match="could not be loaded"):
        load_model_bundle(invalid_path)


def test_report_marks_metrics_undefined_when_holdout_lacks_a_class(tmp_path):
    feature_path = tmp_path / "features.csv"
    labels_path = tmp_path / "labels.csv"
    feature_path.write_text("features", encoding="utf-8")
    labels_path.write_text("labels", encoding="utf-8")
    labels = pd.DataFrame(
        [
            {
                "record_id": "id-1",
                "ground_truth": "normal",
                "scenario_id": "",
                "scenario_category": "normal",
                "scenario_window_id": "",
            },
            {
                "record_id": "id-2",
                "ground_truth": "normal",
                "scenario_id": "",
                "scenario_category": "normal",
                "scenario_window_id": "",
            },
        ],
        columns=LABEL_COLUMNS,
    )
    predictions = [
        {
            "record_id": "id-1",
            "is_anomaly": False,
            "anomaly_score": -0.2,
        },
        {
            "record_id": "id-2",
            "is_anomaly": False,
            "anomaly_score": -0.1,
        },
    ]
    metadata = {
        "training": {
            "period_observation_count": 4,
            "normal_training_observation_count": 4,
            "abnormal_training_period_observation_count": 0,
            "date_range": {"start": "2025-01-01", "end": "2025-01-04"},
            "cohort_construction": "normal-only",
        },
        "threshold_behavior": {
            "anomaly_score_threshold": 0.0,
            "threshold_optimized_on_holdout": False,
        },
        "evaluation": {
            "observation_count": 2,
            "date_range": {"start": "2025-01-05", "end": "2025-01-06"},
        },
    }

    report = _build_evaluation_report(
        predictions,
        labels,
        metadata,
        feature_path,
        labels_path,
    )

    assert report["holdout"]["metrics"]["roc_auc"] is None
    assert report["holdout"]["metrics"]["balanced_accuracy"] is None
    assert report["holdout"]["undefined_metric_reasons"]["roc_auc"]
    assert report["holdout"]["undefined_metric_reasons"]["balanced_accuracy"]


def create_api_app(root: Path, model_source: Path | None) -> tuple[object, Path]:
    storage_root = root / "data"
    processed = storage_root / "processed"
    processed.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(SOURCE_FEATURES, processed / "processed_features.csv")
    model_path = root / "models" / "isolation_forest.joblib"
    if model_source is not None:
        model_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(model_source, model_path)
    settings = Settings(
        environment="test",
        storage_root=storage_root,
        model_artifact_path=model_path,
        jwt_secret_key=TEST_JWT_SECRET,
        _env_file=None,
    )
    return create_app(settings), storage_root


def test_api_model_status_metadata_and_predictions(trained_model, tmp_path):
    app, _ = create_api_app(tmp_path, trained_model["model"])

    with TestClient(app) as client:
        status = client.get("/api/v1/model/status")
        metadata = client.get("/api/v1/model/metadata")
        predictions = client.get("/api/v1/model/predictions")

    assert status.status_code == 200
    assert status.json() == {
        "status": "ready",
        "model_version": "0.1.0",
        "feature_count": 72,
    }
    assert metadata.status_code == 200
    assert metadata.json()["feature_count"] == 72
    assert "model_artifact_path" not in metadata.text
    assert str(tmp_path).lower() not in metadata.text.lower()
    assert predictions.status_code == 200
    body = predictions.json()
    assert body["prediction_count"] == 215
    assert len(body["predictions"]) == 215
    first = body["predictions"][0]
    assert first["record_id"] == "SYN-LAYER-0001"
    assert first["farm_id"] == "SYN-FARM-001"
    assert first["flock_id"] == "SYN-LAYER-001"
    assert first["recorded_at"] == "2025-05-01T09:00:00+00:00"
    assert set(first) == {
        "record_id",
        "farm_id",
        "flock_id",
        "recorded_at",
        "is_anomaly",
        "anomaly_label",
        "anomaly_score",
        "model_version",
    }
    assert str(tmp_path).lower() not in predictions.text.lower()


def test_api_returns_service_unavailable_when_model_is_missing(tmp_path):
    app, _ = create_api_app(tmp_path, None)

    with TestClient(app) as client:
        for endpoint in (
            "/api/v1/model/status",
            "/api/v1/model/metadata",
            "/api/v1/model/predictions",
        ):
            response = client.get(endpoint)
            assert response.status_code == 503
            assert "not trained" in response.json()["detail"]
            assert str(tmp_path).lower() not in response.text.lower()


def test_api_handles_invalid_model_artifact_without_exposing_paths(tmp_path):
    app, _ = create_api_app(tmp_path, None)
    model_path = tmp_path / "models" / "isolation_forest.joblib"
    model_path.parent.mkdir(parents=True, exist_ok=True)
    model_path.write_bytes(b"invalid model artifact")
    app.state.settings.model_artifact_path = model_path

    with TestClient(app) as client:
        response = client.get("/api/v1/model/status")

    assert response.status_code == 503
    assert response.json() == {"detail": "Anomaly detection model artifact is invalid"}
    assert str(tmp_path).lower() not in response.text.lower()


def test_api_rejects_invalid_feature_artifact_without_exposing_paths(
    trained_model,
    tmp_path,
):
    app, storage_root = create_api_app(tmp_path, trained_model["model"])
    feature_path = storage_root / "processed" / "processed_features.csv"
    features = read_features(feature_path).drop(columns=[FEATURE_COLUMNS[0]])
    features.to_csv(feature_path, index=False, lineterminator="\n")

    with TestClient(app) as client:
        response = client.get("/api/v1/model/predictions")

    assert response.status_code == 422
    assert "feature contract" in response.json()["detail"]
    assert str(tmp_path).lower() not in response.text.lower()


def test_api_rejects_nonnumeric_model_feature(trained_model, tmp_path):
    app, storage_root = create_api_app(tmp_path, trained_model["model"])
    feature_path = storage_root / "processed" / "processed_features.csv"
    features = read_features(feature_path)
    features[FEATURE_COLUMNS[0]] = features[FEATURE_COLUMNS[0]].astype(str)
    features.loc[10, FEATURE_COLUMNS[0]] = "not-numeric"
    features.to_csv(feature_path, index=False, lineterminator="\n")

    with TestClient(app) as client:
        response = client.get("/api/v1/model/predictions")

    assert response.status_code == 422
    assert response.json() == {"detail": "Processed model features must be numeric"}
    assert str(tmp_path).lower() not in response.text.lower()


def test_api_reports_missing_processed_features_as_unavailable(
    trained_model,
    tmp_path,
):
    app, storage_root = create_api_app(tmp_path, trained_model["model"])
    (storage_root / "processed" / "processed_features.csv").unlink()

    with TestClient(app) as client:
        response = client.get("/api/v1/model/predictions")

    assert response.status_code == 503
    assert response.json() == {"detail": "Processed feature data is unavailable"}
