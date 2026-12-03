import json
from pathlib import Path

from releasegate_core.schema_export import (
    PUBLIC_MODELS,
    SCHEMA_DIR,
    main,
    render_schemas,
    stale_files,
    write_schemas,
)


def test_committed_schemas_are_current() -> None:
    assert stale_files() == [], "run: uv run python -m releasegate_core.schema_export"


def test_every_public_model_has_a_schema_file() -> None:
    names = set(render_schemas())
    assert names == {f"{stem}.schema.json" for stem in PUBLIC_MODELS}
    assert SCHEMA_DIR.name == "releasegate-1.0"


def test_envelope_schema_uses_the_schema_alias() -> None:
    envelope = json.loads(render_schemas()["envelope.schema.json"])
    assert "schema" in envelope["properties"]
    assert "schema_version" not in envelope["properties"]
    assert envelope["properties"]["schema"]["const"] == "releasegate/1.0"


def test_check_detects_a_stale_file(tmp_path: Path) -> None:
    write_schemas(tmp_path)
    assert stale_files(tmp_path) == []
    (tmp_path / "finding.schema.json").write_text("{}\n")
    (tmp_path / "obsolete.schema.json").write_text("{}\n")
    assert stale_files(tmp_path) == ["finding.schema.json", "obsolete.schema.json"]


def test_main_check_passes_on_committed_schemas() -> None:
    assert main(["--check"]) == 0
