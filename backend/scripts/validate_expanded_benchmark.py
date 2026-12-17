import argparse
import json
from pathlib import Path

from backend.app.services.expanded_benchmark import BENCHMARK_ROOT, validate_expanded_benchmark


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate the isolated expanded_v1 synthetic benchmark"
    )
    parser.add_argument("--root", type=Path, default=BENCHMARK_ROOT)
    args = parser.parse_args()
    result = validate_expanded_benchmark(args.root)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
