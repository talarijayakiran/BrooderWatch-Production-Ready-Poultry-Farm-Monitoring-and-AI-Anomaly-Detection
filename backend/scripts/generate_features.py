import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from backend.app.services.csv_ingestion import validate_csv
from backend.app.services.feature_engineering import (
    engineer_features,
    write_feature_artifacts,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_ROOT = PROJECT_ROOT / "data"


def generate_feature_artifacts(data_root: Path) -> dict[str, Path]:
    data_root = data_root.expanduser().resolve()
    raw_path = data_root / "raw" / "layer_observations.csv"
    farm_config_path = data_root / "configs" / "farm_config.json"
    flock_config_path = data_root / "configs" / "flock_config.json"
    raw_content = raw_path.read_bytes()
    farm_config_content = farm_config_path.read_bytes()
    flock_config_content = flock_config_path.read_bytes()

    validation = validate_csv(raw_content)
    if not validation.is_valid:
        raise ValueError(f"Raw observations failed CSV validation: {validation.validation_payload()}")
    observations = pd.read_csv(
        raw_path,
        dtype=str,
        keep_default_na=False,
        encoding="utf-8-sig",
    )
    farm_config = json.loads(farm_config_content)
    flock_config = json.loads(flock_config_content)
    features, report = engineer_features(observations, farm_config, flock_config)
    report["source_artifact_sha256"] = {
        "layer_observations.csv": hashlib.sha256(raw_content).hexdigest().upper(),
        "farm_config.json": hashlib.sha256(farm_config_content).hexdigest().upper(),
        "flock_config.json": hashlib.sha256(flock_config_content).hexdigest().upper(),
    }
    return write_feature_artifacts(data_root, features, report)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate leakage-resistant BrooderWatch feature artifacts"
    )
    parser.add_argument(
        "--data-root",
        type=Path,
        default=DEFAULT_DATA_ROOT,
        help="Project data directory (defaults to ./data)",
    )
    args = parser.parse_args()
    artifacts = generate_feature_artifacts(args.data_root)
    report = json.loads(artifacts["quality_report"].read_text(encoding="utf-8"))
    for name, path in artifacts.items():
        print(f"{name}: {path}")
    print(
        f"Observations: {report['output_observation_count']}; "
        f"features: {report['generated_feature_count']}"
    )


if __name__ == "__main__":
    main()
