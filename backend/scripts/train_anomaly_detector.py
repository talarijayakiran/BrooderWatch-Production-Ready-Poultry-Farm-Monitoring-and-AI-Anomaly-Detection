import argparse
import logging
from pathlib import Path

from backend.app.core.logging import configure_logging
from backend.app.services.anomaly_detection import train_and_evaluate

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_ROOT = PROJECT_ROOT / "data"
DEFAULT_MODEL_PATH = PROJECT_ROOT / "models" / "isolation_forest.joblib"
DEFAULT_EVALUATION_DIR = DEFAULT_DATA_ROOT / "evaluation"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train and chronologically evaluate BrooderWatch anomaly detection"
    )
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    parser.add_argument("--model-path", type=Path, default=DEFAULT_MODEL_PATH)
    parser.add_argument("--evaluation-dir", type=Path, default=DEFAULT_EVALUATION_DIR)
    args = parser.parse_args()
    configure_logging()
    data_root = args.data_root.expanduser().resolve()
    outputs = train_and_evaluate(
        data_root / "processed" / "processed_features.csv",
        data_root / "labels" / "scenario_labels.csv",
        args.model_path,
        args.evaluation_dir,
    )
    for name, path in outputs.items():
        logging.getLogger(__name__).info("Generated %s: %s", name, path)


if __name__ == "__main__":
    main()
