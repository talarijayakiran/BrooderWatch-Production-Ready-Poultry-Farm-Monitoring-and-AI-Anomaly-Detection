import argparse
import logging
from pathlib import Path

from backend.app.services.phase04_v2_experiment import (
    BENCHMARK_ROOT,
    DEFAULT_OUTPUT_DIR,
)
from backend.app.services.phase04_v2_final_evaluation import (
    run_final_holdout_evaluation,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate the frozen Phase 04 v2 candidate on the final holdout"
    )
    parser.add_argument("--benchmark-root", type=Path, default=BENCHMARK_ROOT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace only the final holdout experiment outputs",
    )
    args = parser.parse_args()
    outputs = run_final_holdout_evaluation(
        args.benchmark_root,
        args.output_dir,
        overwrite=args.overwrite,
    )
    for name, path in outputs.items():
        logging.getLogger(__name__).info("Generated %s: %s", name, path)


if __name__ == "__main__":
    main()
