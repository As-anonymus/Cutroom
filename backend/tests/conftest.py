import os, tempfile
os.environ["CUTROOM_DATA"] = tempfile.mkdtemp(prefix="cutroom-test-"); os.environ.pop("DATABASE_URL", None)
import pytest
from app import db, jobs
from app.db import Base, engine
@pytest.fixture(autouse=True)
def fresh():
    from app import assemble, automation, generate, publish, research  # noqa: register handlers
    from app.security import limiter
    Base.metadata.drop_all(engine); Base.metadata.create_all(engine); limiter.h.clear(); saved = dict(jobs.HANDLERS); yield
    jobs.HANDLERS.clear(); jobs.HANDLERS.update(saved)
