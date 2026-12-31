import os

import pytest
from sqlalchemy import create_engine

from opsledger.store import database_url, metadata

POSTGRES = os.environ.get("OPSLEDGER_TEST_POSTGRES")


@pytest.fixture(params=["sqlite", "postgres"] if POSTGRES else ["sqlite"])
def database(request, tmp_path):
    """An empty database of each kind this machine can offer."""
    if request.param == "sqlite":
        return str(tmp_path / "t.db")
    engine = create_engine(database_url(POSTGRES))
    metadata.drop_all(engine)
    engine.dispose()
    return POSTGRES
