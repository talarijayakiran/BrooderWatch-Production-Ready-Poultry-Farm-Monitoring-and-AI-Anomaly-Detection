import argparse
from pathlib import Path

from backend.app.services.expanded_benchmark import (
    BENCHMARK_ROOT,
    generate_expanded_benchmark,
    load_generation_config,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate the isolated expanded_v1 synthetic benchmark"
    )
    parser.add_argument("--output-root", type=Path, default=BENCHMARK_ROOT)
    parser.add_argument(
        "--config",
        type=Path,
        default=BENCHMARK_ROOT / "configs" / "generation_config.json",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Regenerate files only within the expanded benchmark directory",
    )
    args = parser.parse_args()
    outputs = generate_expanded_benchmark(
        args.output_root,
        load_generation_config(args.config),
        overwrite=args.overwrite,
    )
    for name, path in outputs.items():
        print(f"{name}: {path}")


if __name__ == "__main__":
    main()
