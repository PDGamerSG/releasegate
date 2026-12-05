"""Ingestion (SPEC §5, tool 1): classify, route, extract and ground a package's files.

See :mod:`.pipeline` for the steps, :mod:`.readers` for the reader registry and
:mod:`.folder` for reading a package folder and the command line.
"""

from releasegate_docai.ingest.folder import as_of_moment, folder_files, ingest_folder
from releasegate_docai.ingest.pipeline import (
    MAX_FILES,
    TAG_WORDS,
    FileReport,
    IngestedDocuments,
    IngestResult,
    InputFile,
    PackageTypeError,
    UnknownDocument,
    ingest_documents,
    ingest_envelope,
    ingest_package,
    package_type_from_tag,
)
from releasegate_docai.ingest.readers import (
    DEFAULT_READERS,
    Extracted,
    ReadContext,
    Reader,
    ReaderRegistry,
    with_readers,
)

__all__ = [
    "DEFAULT_READERS",
    "MAX_FILES",
    "TAG_WORDS",
    "Extracted",
    "FileReport",
    "IngestResult",
    "IngestedDocuments",
    "InputFile",
    "PackageTypeError",
    "ReadContext",
    "Reader",
    "ReaderRegistry",
    "UnknownDocument",
    "as_of_moment",
    "folder_files",
    "ingest_documents",
    "ingest_envelope",
    "ingest_folder",
    "ingest_package",
    "package_type_from_tag",
    "with_readers",
]
