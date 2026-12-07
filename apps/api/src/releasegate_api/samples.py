"""Synthetic sample packages for the sandbox (``/v1/samples``).

A visitor with no documents to hand can load one of the repository's synthetic packages
into the sandbox, remove or replace files, and send the rest to ``POST /v1/assess`` like
any upload. These routes only list and serve those files. They state no expected
outcome: the decision always comes from the assessment of the files that are sent.

Only files named in a project's ``manifest.json`` are served, and only while their
bytes still match the manifest's sha256, so what a visitor downloads is the labeled
synthetic set and nothing else under the corpus folder.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from releasegate_api.problems import ProblemError
from releasegate_api.resources import Resources, get_resources
from releasegate_api.settings import ApiSettings

router = APIRouter(prefix="/samples", tags=["samples"])

SAMPLE_PROJECTS = ("ALPHA", "BETA", "GAMMA")
"""The projects offered: complete synthetic projects, each with its own policy."""
PROJECT_FOLDER = "project"
NOT_FOUND = "sample-not-found"

_FROZEN = ConfigDict(frozen=True, extra="forbid")


class SampleFile(BaseModel):
    model_config = _FROZEN

    name: str
    scope: Literal["package", "project"] = Field(
        description="`package` for the package's own files, `project` for the contract, "
        "authority matrix and schedule its project shares."
    )
    bytes: int
    sha256: str
    path: str = Field(description="Path on this API that serves the file.")


class SamplePackage(BaseModel):
    model_config = _FROZEN

    project_id: str
    package_id: str
    files: list[SampleFile]


class SampleList(BaseModel):
    model_config = _FROZEN

    synthetic_data: Literal[True] = True
    samples: list[SamplePackage]


class _ManifestFile(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    path: str
    sha256: str
    bytes: int


class _Manifest(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")

    synthetic: Literal[True]
    project: str
    files: list[_ManifestFile]


def _manifest(settings: ApiSettings, project_id: str) -> _Manifest | None:
    """The manifest of a sample project that also has a release policy, else ``None``."""
    if project_id not in SAMPLE_PROJECTS:
        return None
    if not (settings.policies_dir / f"{project_id.lower()}.yaml").is_file():
        return None
    try:
        text = (settings.corpus_dir / project_id / "manifest.json").read_text(encoding="utf-8")
        manifest = _Manifest.model_validate(json.loads(text))
    except (OSError, ValueError, ValidationError):
        return None
    return manifest if manifest.project == project_id else None


def _folders(manifest: _Manifest) -> dict[str, list[_ManifestFile]]:
    """Manifest files by their folder; only files exactly one folder deep."""
    folders: dict[str, list[_ManifestFile]] = {}
    for file in manifest.files:
        folder, _, name = file.path.partition("/")
        if folder and name and "/" not in name:
            folders.setdefault(folder, []).append(file)
    return folders


def _sample_file(
    project_id: str, scope: Literal["package", "project"], file: _ManifestFile
) -> SampleFile:
    name = file.path.partition("/")[2]
    return SampleFile(
        name=name,
        scope=scope,
        bytes=file.bytes,
        sha256=file.sha256,
        path=f"/v1/samples/{project_id}/{file.path}",
    )


@router.get(
    "",
    summary="Synthetic sample packages for the sandbox",
    description="Each sample lists one synthetic package's files and its project's shared "
    "files. Send any subset to `POST /v1/assess`; the list states no expected decision.",
)
def list_samples(resources: Annotated[Resources, Depends(get_resources)]) -> SampleList:
    samples: list[SamplePackage] = []
    for project_id in SAMPLE_PROJECTS:
        manifest = _manifest(resources.settings, project_id)
        if manifest is None:
            continue
        folders = _folders(manifest)
        shared = [
            _sample_file(project_id, "project", file) for file in folders.get(PROJECT_FOLDER, [])
        ]
        for package_id in sorted(folders):
            if package_id == PROJECT_FOLDER:
                continue
            own = [_sample_file(project_id, "package", file) for file in folders[package_id]]
            samples.append(
                SamplePackage(project_id=project_id, package_id=package_id, files=own + shared)
            )
    return SampleList(samples=samples)


@router.get(
    "/{project_id}/{folder}/{file_name}",
    summary="One file of a synthetic sample package",
    response_class=Response,
    responses={200: {"content": {"application/octet-stream": {}}}},
)
def sample_file(
    project_id: str,
    folder: str,
    file_name: str,
    resources: Annotated[Resources, Depends(get_resources)],
) -> Response:
    missing = ProblemError(404, NOT_FOUND, "No sample file with that name is on this server.")
    manifest = _manifest(resources.settings, project_id)
    if manifest is None:
        raise missing
    wanted = f"{folder}/{file_name}"
    entry = next((file for file in manifest.files if file.path == wanted), None)
    if entry is None or "/" in file_name:
        raise missing
    path: Path = resources.settings.corpus_dir / project_id / folder / file_name
    try:
        data = path.read_bytes()
    except OSError:
        raise missing from None
    if hashlib.sha256(data).hexdigest() != entry.sha256:
        raise missing
    return Response(
        content=data,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )
