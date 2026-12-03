"""Every ORM model, imported in one place so Alembic sees the full metadata."""

from releasegate_core.db.base import Base
from releasegate_core.db.documents import Document, DocumentPage, ProjectDocument
from releasegate_core.db.events import Event
from releasegate_core.db.extractions import Extraction
from releasegate_core.db.governance import (
    Addendum,
    AuthorityEntry,
    Calendar,
    CommercialStatus,
    ContractClause,
    Delegation,
    Quote,
    ReleaseAuthorization,
    ScheduleActivity,
)
from releasegate_core.db.procurement import (
    NoteClosure,
    POLine,
    PORevision,
    PurchaseOrder,
    ReviewNote,
    Stamp,
    Submittal,
    SubmittalRevision,
    Transmittal,
)
from releasegate_core.db.tenancy import Membership, Organization, Package, Project, User
from releasegate_core.db.verdicts import Run, Verdict

__all__ = [
    "Addendum",
    "AuthorityEntry",
    "Base",
    "Calendar",
    "CommercialStatus",
    "ContractClause",
    "Delegation",
    "Document",
    "DocumentPage",
    "Event",
    "Extraction",
    "Membership",
    "NoteClosure",
    "Organization",
    "POLine",
    "PORevision",
    "Package",
    "Project",
    "ProjectDocument",
    "PurchaseOrder",
    "Quote",
    "ReleaseAuthorization",
    "ReviewNote",
    "Run",
    "ScheduleActivity",
    "Stamp",
    "Submittal",
    "SubmittalRevision",
    "Transmittal",
    "User",
    "Verdict",
]
