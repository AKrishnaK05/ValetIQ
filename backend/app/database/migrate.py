"""Deployment entrypoint for guarded Alembic upgrades and ORM drift checks."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from alembic import command
from alembic.config import Config
from alembic.util import CommandError
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import DeploymentConfigurationError, get_settings
from app.database.schema_validation import SchemaMismatch


def alembic_config() -> Config:
    return Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["upgrade", "check"], nargs="?", default="upgrade")
    args = parser.parse_args()
    try:
        settings = get_settings()
        settings.validate_deployment()
        config = alembic_config()
        config.attributes["verify_schema"] = True
        if args.action == "check":
            command.check(config)
        else:
            command.upgrade(config, "head")
            print("ValetIQ database is at the operational head.")
    except (DeploymentConfigurationError, SchemaMismatch) as error:
        print(f"Database migration stopped: {error}", file=sys.stderr)
        return 1
    except (CommandError, SQLAlchemyError, OSError, ValueError, RuntimeError) as error:
        # Driver and SQLAlchemy exception text can include credentials or row contents.
        print(
            f"Database migration stopped ({type(error).__name__}). "
            "Check connectivity, revision history and existing constraints on a restored copy.",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
