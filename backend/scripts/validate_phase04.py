import argparse
import logging
from pathlib import Path

from backend.app.core.logging import configure_logging
from backend.app.services.phase04_validation import run_phase04_validation

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_ROOT = PROJECT_ROOT / "data"
DEFAULT_OUTPUT_DIR = DEFAULT_DATA_ROOT / "evaluation"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run isolated chronological Phase 04 model validation"
    )
    parser.add_argument("--data-root", type=Path, default=DEFAULT_DATA_ROOT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()
    configure_logging()
    data_root = args.data_root.expanduser().resolve()
    outputs = run_phase04_validation(
        data_root / "processed" / "processed_features.csv",
        data_root / "labels" / "scenario_labels.csv",
        args.output_dir,
    )
    for name, path in outputs.items():
        logging.getLogger(__name__).info("Generated %s: %s", name, path)


if __name__ == "__main__":
    main()
