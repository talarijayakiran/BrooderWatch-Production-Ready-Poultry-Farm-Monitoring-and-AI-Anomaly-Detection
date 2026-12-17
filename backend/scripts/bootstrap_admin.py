import argparse
import getpass
import logging
import os
from pathlib import Path
import sys

from backend.app.core.config import Settings
from backend.app.core.logging import configure_logging
from backend.app.services.auth import AuthError, UserStore
from backend.app.services.storage import LocalFileStorage

logger = logging.getLogger(__name__)


def _read_password(password_env: str | None) -> str:
    if password_env is not None:
        env_name = password_env.strip()
        if not env_name:
            raise ValueError("--password-env must be a non-empty environment variable name")
        secret = os.environ.get(env_name)
        if not secret:
            raise ValueError(f"Environment variable '{env_name}' is not set or empty")
        return secret

    first = getpass.getpass("Administrator password (min 12 chars): ")
    second = getpass.getpass("Confirm administrator password: ")
    if first != second:
        raise ValueError("Entered passwords do not match")
    return first


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Bootstrap the initial BrooderWatch farm_admin account safely"
    )
    parser.add_argument(
        "--storage-root",
        type=Path,
        default=None,
        help="Override storage root directory (defaults to BROODERWATCH_STORAGE_ROOT / Settings)",
    )
    parser.add_argument(
        "--username",
        required=True,
        help="Administrator username or email identifier",
    )
    parser.add_argument(
        "--farm-id",
        dest="farm_ids",
        action="append",
        required=True,
        help="Authorized farm_id for the administrator (repeatable)",
    )
    parser.add_argument(
        "--password-env",
        default=None,
        help="Read password from the named environment variable instead of interactive prompt",
    )
    args = parser.parse_args(argv)
    configure_logging()

    settings = Settings()
    storage_root = (
        args.storage_root.expanduser().resolve()
        if args.storage_root is not None
        else settings.storage_root
    )
    storage = LocalFileStorage(storage_root)
    storage.ensure_directories()
    user_store = UserStore(storage)

    try:
        password = _read_password(args.password_env)
        admin = user_store.bootstrap_admin(
            username=args.username,
            password=password,
            authorized_farm_ids=args.farm_ids,
        )
    except (AuthError, ValueError) as exc:
        logger.error("Administrator bootstrap failed: %s", exc)
        return 1

    logger.info(
        "Bootstrapped farm_admin user_id=%s username=%s farms=%s",
        admin.user_id,
        admin.username,
        ",".join(admin.authorized_farm_ids),
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
