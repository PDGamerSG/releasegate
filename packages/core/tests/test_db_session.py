import pytest
from sqlalchemy import String, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from releasegate_core.db.base import NAMING_CONVENTION, Base
from releasegate_core.db.session import make_engine, session_scope
from releasegate_core.settings import CoreSettings


class _ProbeBase(DeclarativeBase):
    """Separate metadata so the probe table never leaks into the real schema."""


class _Probe(_ProbeBase):
    __tablename__ = "probe_for_session_tests"
    id: Mapped[str] = mapped_column(String, primary_key=True)


def test_settings_read_rg_prefixed_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RG_DATABASE_URL", "postgresql+psycopg://u:p@db:5432/x")
    assert CoreSettings().database_url == "postgresql+psycopg://u:p@db:5432/x"


def test_session_scope_commits_and_rolls_back() -> None:
    engine = make_engine("sqlite+pysqlite:///:memory:", echo=False)
    _Probe.__table__.create(engine)  # type: ignore[attr-defined]
    with session_scope(engine) as session:
        session.add(_Probe(id="kept"))

    def add_then_fail() -> None:
        with session_scope(engine) as session:
            session.add(_Probe(id="dropped"))
            session.flush()
            raise RuntimeError("boom")

    with pytest.raises(RuntimeError):
        add_then_fail()
    with session_scope(engine) as session:
        assert session.scalars(select(_Probe.id)).all() == ["kept"]


def test_engine_hides_document_parameters(caplog: pytest.LogCaptureFixture) -> None:
    sentinel = "SYNTHETIC_PRIVATE_DOCUMENT_SENTINEL"
    engine = make_engine("sqlite+pysqlite:///:memory:", echo=True)
    with engine.connect() as conn:
        assert conn.scalar(text("SELECT :value"), {"value": sentinel}) == sentinel
        with pytest.raises(DBAPIError) as exc:
            conn.execute(text("SELECT :value FROM missing_table"), {"value": sentinel})
    assert "SELECT" in caplog.text
    assert sentinel not in caplog.text
    assert sentinel not in str(exc.value)


def test_constraint_names_follow_the_convention() -> None:
    assert NAMING_CONVENTION["fk"].startswith("fk_")
    assert Base.metadata.naming_convention == NAMING_CONVENTION


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("postgresql+psycopg://u:p@db.invalid:5432/x", {"connect_timeout": 3}),
        ("sqlite+pysqlite:///:memory:", {}),
    ],
)
def test_connect_timeout_reaches_postgres_only(
    monkeypatch: pytest.MonkeyPatch, url: str, expected: dict[str, object]
) -> None:
    seen: dict[str, object] = {}

    def fake_create_engine(target: str, **kwargs: object) -> object:
        seen.update(kwargs)
        return object()

    monkeypatch.setattr("releasegate_core.db.session.create_engine", fake_create_engine)
    make_engine(url, echo=False, connect_timeout_s=3)
    assert seen["connect_args"] == expected
