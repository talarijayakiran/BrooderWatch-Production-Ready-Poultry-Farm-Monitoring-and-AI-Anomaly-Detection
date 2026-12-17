import argparse
import logging
from pathlib import Path

from backend.app.services.phase04_v2_experiment import (
    BENCHMARK_ROOT,
    DEFAULT_OUTPUT_DIR,
    run_phase04_v2_experiment,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the isolated Phase 04 v2 validation experiment"
    )
    parser.add_argument("--benchmark-root", type=Path, default=BENCHMARK_ROOT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Replace only the Phase 04 v2 experiment outputs",
    )
    args = parser.parse_args()
    outputs = run_phase04_v2_experiment(
        args.output_dir,
        args.benchmark_root,
        overwrite=args.overwrite,
    )
    for name, path in outputs.items():
        logging.getLogger(__name__).info("Generated %s: %s", name, path)


if __name__ == "__main__":
    main()
