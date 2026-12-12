"""CLI script to import an organizations YAML file into the OpenSource Pulse database."""

import asyncio
import sys
from pathlib import Path

from app.db.base import Base
from app.db.session import get_engine, get_session_factory
from app.services.config_loader import import_organizations_yaml


async def main(yaml_path: Path) -> None:
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    factory = get_session_factory()
    async with factory() as session:
        stats = await import_organizations_yaml(session, yaml_path)
        print(f"Import complete: {stats}")
    await engine.dispose()


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("config/organizations.example.yaml")
    asyncio.run(main(target))
