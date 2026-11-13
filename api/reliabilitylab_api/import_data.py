"""Import registered datasets into a migrated database."""

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from reliabilitylab_api.config import Settings
from reliabilitylab_api.repository import import_datasets


def main() -> None:
    """Connect using DATABASE_URL and atomically import the dataset registry."""
    engine = create_engine(Settings().database_url)
    try:
        with Session(engine) as session, session.begin():
            count = import_datasets(session)
        print(f"已导入或确认 {count} 个数据集")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
