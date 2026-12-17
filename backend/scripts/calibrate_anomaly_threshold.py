import argparse
import logging
from pathlib import Path

from backend.app.core.logging import configure_logging
from backend.app.services.threshold_calibration import run_threshold_calibration_experiment

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_ROOT = PROJECT_ROOT / "data"
DEFAULT_OUTPUT_PATH = DEFAULT_DATA_ROOT / "evaluation" / "threshold_calibration_experiment.json"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run an isolated chronological training-only threshold experiment"
    )
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    parser.add_argument("--output-path", type=Path, default=DEFAULT_OUTPUT_PATH)
    args = parser.parse_args()
    configure_logging()
    data_root = args.data_root.expanduser().resolve()
    output_path = run_threshold_calibration_experiment(
        data_root / "processed" / "processed_features.csv",
        data_root / "labels" / "scenario_labels.csv",
        args.output_path,
    )
    logging.getLogger(__name__).info(
        "Generated isolated threshold calibration experiment: %s",
        output_path,
    )


if __name__ == "__main__":
    main()
