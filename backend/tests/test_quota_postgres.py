"""Parallel-scan quota tests. They need real row locks, so they need Postgres.

Skipped unless ``TEST_POSTGRES_URL`` is set (CI sets it). Tables are created in
a throwaway schema, which is dropped afterwards.
"""

from __future__ import annotations

import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.exceptions import ForbiddenError
from app.models.scan import Scan
from app.models.user import User
from app.services import quota_service, scan_service

_URL = os.environ.get("TEST_POSTGRES_URL")
pytestmark = pytest.mark.skipif(not _URL, reason="TEST_POSTGRES_URL is not set")


@pytest.fixture
def sessions():
    schema = f"test_{uuid.uuid4().hex}"
    admin = create_engine(_URL)
    with admin.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
    engine = create_engine(
        _URL,
        pool_size=10,
        connect_args={"options": f"-csearch_path={schema} -clock_timeout=20s"},
    )
    try:
        Base.metadata.create_all(engine)
        yield sessionmaker(bind=engine, autoflush=False)
    finally:
        engine.dispose()
        with admin.begin() as conn:
            conn.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        admin.dispose()


@pytest.fixture
def user_id(sessions) -> int:
    with sessions() as db:
        user = User(email="race@example.com", hashed_password="x")
        db.add(user)
        db.commit()
        return user.id


def test_parallel_scans_cannot_pass_the_cap(sessions, user_id, monkeypatch) -> None:
    real_count = quota_service.count_scans_today

    def _slow_count(db, uid):  # noqa: ANN001
        used = real_count(db, uid)
        time.sleep(0.2)  # without the lock, every thread would read 0 here
        return used

    monkeypatch.setattr(quota_service, "count_scans_today", _slow_count)

    def _reserve(_: int) -> bool:
        with sessions() as db:
            try:
                scan_service._reserve_scan(db, user_id, None, None)
                return True
            except ForbiddenError:
                return False

    with ThreadPoolExecutor(8) as pool:
        accepted = list(pool.map(_reserve, range(8)))

    assert accepted.count(True) == 3
    with sessions() as db:
        assert db.query(Scan).count() == 3


def test_lock_is_released_after_reserving_and_refusing(sessions, user_id) -> None:
    """A held lock would freeze the app: other requests wait on it."""

    def _assert_unlocked() -> None:
        with sessions() as other:
            other.query(User).filter(User.id == user_id).with_for_update(
                nowait=True
            ).one()

    with sessions() as db:
        for _ in range(3):
            scan_service._reserve_scan(db, user_id, None, None)
            _assert_unlocked()
        with pytest.raises(ForbiddenError):
            scan_service._reserve_scan(db, user_id, None, None)
        _assert_unlocked()
