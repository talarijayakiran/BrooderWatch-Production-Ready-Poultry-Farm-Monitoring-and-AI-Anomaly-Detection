"""Recover the existing synthetic farm administrator from a local console."""

import argparse
import getpass
import logging
from pathlib import Path
import sys
import warnings

from backend.app.core.config import Settings
from backend.app.core.logging import configure_logging
from backend.app.services.auth import AuthError, UserNotFoundError, UserStore
from backend.app.services.storage import LocalFileStorage

logger = logging.getLogger(__name__)

RECOVERY_USERNAME = "owner@example.com"
RECOVERY_FARM_ID = "SYN-FARM-001"


def _read_confirmed_password() -> str:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            password = getpass.getpass("New Farm Admin password: ")
            confirmation = getpass.getpass("Confirm new password: ")
    except getpass.GetPassWarning as exc:
        raise ValueError("Hidden password input is unavailable; run this command in a terminal") from exc

    if password != confirmation:
        raise ValueError("The passwords did not match")
    return password


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Reset the existing SYN-FARM-001 Farm Admin password locally"
    )
    parser.add_argument(
        "--storage-root",
        type=Path,
        default=None,
        help="Use the backend's configured storage root by default",
    )
    args = parser.parse_args(argv)
    configure_logging()

    try:
        settings = Settings()
        storage_root = (
            args.storage_root.expanduser().resolve()
            if args.storage_root is not None
            else settings.storage_root
        )
        password = _read_confirmed_password()
        UserStore(LocalFileStorage(storage_root)).reset_farm_admin_password(
            RECOVERY_USERNAME,
            password,
            required_farm_id=RECOVERY_FARM_ID,
        )
    except UserNotFoundError:
        logger.error("Password recovery failed: the configured Farm Admin account was not found")
        return 1
    except (AuthError, OSError, ValueError, EOFError) as exc:
        logger.error("Password recovery failed (%s)", type(exc).__name__)
        return 1

    logger.info("Farm Admin password reset completed; existing access tokens were invalidated")
    return 0


if __name__ == "__main__":
    sys.exit(main())
