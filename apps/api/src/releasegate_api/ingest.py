"""Upload a package's documents and get its records back (``POST /v1/ingest``).

The route runs ``ingest_documents`` (SPEC §5, tool 1) on a multipart upload: one
package's files, plus its project's files (contract, authority matrix, schedule). It
answers with the ``releasegate/1.0`` envelope and the ``PackageRecords`` snapshot, in
which every value cites the document that prints it. Nothing is stored and no model is
called. File contents are never logged.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile
from starlette.concurrency import run_in_threadpool

from releasegate_api.problems import ProblemError
from releasegate_core.enums import PackageType
from releasegate_docai.ingest import (
    IngestedDocuments,
    InputFile,
    PackageTypeError,
    as_of_moment,
    ingest_documents,
)

MAX_FILES = 100
"""Most files one upload may carry."""
MAX_FILE_BYTES = 20 * 1024 * 1024
"""Largest single file."""
MAX_TOTAL_BYTES = 60 * 1024 * 1024
"""Largest upload, all files together."""
_CHUNK = 1024 * 1024

router = APIRouter(prefix="/ingest", tags=["ingest"])


def as_of_form(text: str) -> datetime:
    try:
        value: date | datetime = date.fromisoformat(text)
    except ValueError:
        try:
            value = datetime.fromisoformat(text)
        except ValueError as error:
            raise ProblemError(
                422, "ingest-input", "as_of is not an ISO date or date and time."
            ) from error
    try:
        return as_of_moment(value)
    except ValueError as error:
        raise ProblemError(
            422, "ingest-input", "as_of needs a time zone, e.g. 2026-12-07T12:00:00Z."
        ) from error


async def read_upload(upload: UploadFile, used: int) -> bytes:
    """The file's bytes, refusing a file or an upload that is too large while reading."""
    parts: list[bytes] = []
    size = 0
    while chunk := await upload.read(_CHUNK):
        size += len(chunk)
        if size > MAX_FILE_BYTES:
            raise ProblemError(413, "upload-too-large", "A file is larger than 20 MB.")
        if used + size > MAX_TOTAL_BYTES:
            raise ProblemError(413, "upload-too-large", "The files are larger than 60 MB together.")
        parts.append(chunk)
    return b"".join(parts)


@router.post(
    "",
    summary="Read one package's documents into cited records",
    description="Multipart upload of one package's files and its project's files (PDF, "
    ".eml/.msg, .xlsx/.csv, .xer/.xml), at most 100 files, 20 MB each and 60 MB together. "
    "Each file is hashed (a second copy of the same bytes is listed as a duplicate and "
    "read once), classified from its own text, and read by the extractors for its type. "
    "A value is kept only when the document prints it. Returns the `ingest_documents` "
    "envelope and the `PackageRecords` snapshot for the package tools. `as_of` is a date "
    "(noon UTC that day) or a date and time with a zone. `package_type` is needed only "
    "when neither the package tag nor the documents name it.",
)
async def ingest(
    files: Annotated[list[UploadFile], File(description="The documents.")],
    project_id: Annotated[str, Form(min_length=1, max_length=64)],
    package_id: Annotated[str, Form(min_length=1, max_length=64)],
    as_of: Annotated[str, Form(description="e.g. 2026-12-07 or 2026-12-07T12:00:00Z")],
    package_type: Annotated[PackageType | None, Form()] = None,
    synthetic_data: Annotated[bool, Form()] = False,
) -> IngestedDocuments:
    if not files:
        raise ProblemError(422, "ingest-input", "Upload at least one file.")
    if len(files) > MAX_FILES:
        raise ProblemError(413, "upload-too-large", f"Upload at most {MAX_FILES} files.")
    moment = as_of_form(as_of)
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
            ingest_documents,
            uploads,
            project_id=project_id,
            package_id=package_id,
            as_of=moment,
            package_type=package_type,
            synthetic_data=synthetic_data,
        )
    except PackageTypeError as error:
        raise ProblemError(422, "package-type-unknown", str(error)) from error
