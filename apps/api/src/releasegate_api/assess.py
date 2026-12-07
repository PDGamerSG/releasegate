"""Assess one package from its files (``POST /v1/assess``).

One multipart upload of a package's files and its project's files gets the whole
answer: the files are read and cited (tool 1), readiness is decided under rules R1 to
R10 (tool 6), the controlling purchase order is compared with the approved submittal
(tool 3), the release window is computed (tool 7) and the requests the result calls for
are drafted (tool 9). It is the same ``assess_package`` the MCP server serves. Nothing
is stored or sent. File contents are never logged.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile
from starlette.concurrency import run_in_threadpool

from releasegate_api.ingest import MAX_FILES, as_of_form, read_upload
from releasegate_api.problems import ProblemError
from releasegate_api.readiness import project_policy
from releasegate_api.resources import Resources, get_resources
from releasegate_core.enums import PackageType
from releasegate_docai.ingest import InputFile, PackageTypeError
from releasegate_worker.assess import PackageAssessment, assess_package

router = APIRouter(prefix="/assess", tags=["assess"])


@router.post(
    "",
    summary="Decide whether one package may be released, from its files",
    description="Multipart upload of one package's files and its project's files (PDF, "
    ".eml/.msg, .xlsx/.csv, .xer/.xml), at most 100 files, 20 MB each and 60 MB together. "
    "Returns `decision` (`ready`, `ready_partial`, `blocked` or `needs_human`) and the "
    "`ingest`, `readiness`, `configuration`, `window` and `drafts` envelopes, the files "
    "that could not be read, `timing_ms` and `model_cost_usd`. `ready` appears only when "
    "every rule R1 to R10 passes with cited evidence. Nothing is stored or sent.",
)
async def assess(
    files: Annotated[list[UploadFile], File(description="The documents.")],
    project_id: Annotated[str, Form(min_length=1, max_length=64)],
    package_id: Annotated[str, Form(min_length=1, max_length=64)],
    as_of: Annotated[str, Form(description="e.g. 2026-12-07 or 2026-12-07T12:00:00Z")],
    resources: Annotated[Resources, Depends(get_resources)],
    package_type: Annotated[PackageType | None, Form()] = None,
    synthetic_data: Annotated[bool, Form()] = False,
    owner_furnished: Annotated[
        bool | None, Form(description="OFCI flag. When omitted, use the package documents.")
    ] = None,
) -> PackageAssessment:
    if not files:
        raise ProblemError(422, "ingest-input", "Upload at least one file.")
    if len(files) > MAX_FILES:
        raise ProblemError(413, "upload-too-large", f"Upload at most {MAX_FILES} files.")
    moment = as_of_form(as_of)
    policy = project_policy(resources.settings, project_id)
    uploads: list[InputFile] = []
    used = 0
    for number, upload in enumerate(files, start=1):
        data = await read_upload(upload, used)
        used += len(data)
        if not data:
            raise ProblemError(422, "ingest-input", f"File {number} is empty.")
        uploads.append(InputFile(name=upload.filename or f"upload-{number}", data=data))
    try:
        return await run_in_threadpool(
            assess_package,
            uploads,
            project_id=project_id,
            package_id=package_id,
            as_of=moment,
            policy=policy,
            package_type=package_type,
            synthetic_data=synthetic_data,
            owner_furnished=owner_furnished,
        )
    except PackageTypeError as error:
        raise ProblemError(422, "package-type-unknown", str(error)) from error
    except ValueError as error:
        raise ProblemError(422, "assess-input", str(error)) from error
