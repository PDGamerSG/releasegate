from __future__ import annotations

import re
from datetime import date
from decimal import Decimal
from typing import Any, cast

import pymupdf
import pytest

from releasegate_core.enums import PackageType, Role
from releasegate_synth.documents.po import (
    AttributeValue,
    POLine,
    POStatus,
    PurchaseOrder,
    RevisionEntry,
)
from releasegate_synth.documents.submittal import Sheet, Submittal, SubmittalRevisionEntry
from releasegate_synth.presets import PACKAGE_TITLES, preset
from releasegate_synth.registry import World
from releasegate_synth.schedule import PackagePlan, Schedule, ScheduleCalendar, package_schedule
from releasegate_synth.world import generate_world


@pytest.fixture(scope="session")
def world() -> World:
    return generate_world()


def pdf_pages(data: bytes) -> list[str]:
    """Text layer of each page, as PyMuPDF (the product's PDF reader) extracts it."""
    pages: list[str] = []
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        for page in doc:
            pages.append(str(page.get_text("text")))  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    return pages


def pdf_text(data: bytes) -> str:
    """Text layer of a PDF as one whitespace-normalized string."""
    return re.sub(r"\s+", " ", " ".join(pdf_pages(data)))


def pdf_metadata(data: bytes) -> dict[str, str]:
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        metadata = cast(dict[str, object], doc.metadata or {})  # pyright: ignore[reportUnknownMemberType]
    return {key: str(value) for key, value in metadata.items()}


def make_order(
    world: World,
    package_type: PackageType = PackageType.SWITCHGEAR,
    *,
    status: POStatus = POStatus.EXECUTED,
    **overrides: Any,
) -> PurchaseOrder:
    project = world.project("ALPHA")
    contractor = world.organization(project.contractor_id)
    vendor = world.manufacturers()[0]
    buyer = world.people_at(contractor.id, Role.BUYER)[0]
    manager = world.people_at(contractor.id, Role.PROCUREMENT_MANAGER)[0]
    issued = date(2026, 6, 1)
    signed = status is not POStatus.UNSIGNED
    fields: dict[str, Any] = {
        "po_number": "PO-ALPHA-1001",
        "revision": 0,
        "issued": issued,
        "project_code": project.code,
        "project_name": project.name,
        "site": project.site,
        "buyer_org": contractor,
        "buyer": buyer,
        "vendor": vendor,
        "vendor_contact": world.people_at(vendor.id)[0],
        "package_tag": "SWGR-A",
        "package_type": package_type,
        "package_title": PACKAGE_TITLES[package_type],
        "lines": [
            POLine(
                line=1,
                description=PACKAGE_TITLES[package_type],
                quantity=Decimal(1),
                unit_price=Decimal("1250000"),
            ),
            POLine(
                line=2,
                description="Factory witness testing",
                quantity=Decimal(1),
                unit="LS",
                unit_price=Decimal("18500"),
            ),
        ],
        "attributes": [AttributeValue(key=k, value=v) for k, v in preset(package_type).items()],
        "status": status,
        "history": [
            RevisionEntry(revision=0, issued=issued, description="Original issue", status=status)
        ],
        "signed_by": manager if signed else None,
        "signed_on": issued if signed else None,
        "status_reason": {
            POStatus.ON_HOLD: "Awaiting owner funding approval",
            POStatus.CANCELLED: "Scope moved to a different package",
        }.get(status),
        "required_on_site": date(2027, 3, 15),
    }
    fields.update(overrides)
    return PurchaseOrder(**fields)


def make_submittal(
    world: World,
    package_type: PackageType = PackageType.SWITCHGEAR,
    *,
    revision: str = "A",
    **overrides: Any,
) -> Submittal:
    project = world.project("ALPHA")
    vendor = world.manufacturers()[0]
    values = [AttributeValue(key=k, value=v) for k, v in preset(package_type).items()]
    half = len(values) // 2
    issued = date(2026, 7, 14)
    fields: dict[str, Any] = {
        "number": "26 23 00-003",
        "revision": revision,
        "issued": issued,
        "project_code": project.code,
        "project_name": project.name,
        "site": project.site,
        "contractor": world.organization(project.contractor_id),
        "vendor": vendor,
        "vendor_contact": world.people_at(vendor.id)[0],
        "package_tag": "SWGR-A",
        "package_type": package_type,
        "package_title": PACKAGE_TITLES[package_type],
        "po_number": "PO-ALPHA-1001",
        "spec_section": "26 23 00",
        "sheets": [
            Sheet(number="E-101", title="Ratings and general data", attributes=values[:half]),
            Sheet(
                number="E-102",
                title="Construction and options",
                attributes=values[half:],
                notes=("All dimensions are in millimetres.",),
            ),
        ],
        "history": [
            SubmittalRevisionEntry(
                revision=revision, issued=issued, description="Issued for review"
            )
        ],
    }
    fields.update(overrides)
    return Submittal(**fields)


SCHEDULE_START = date(2026, 9, 7)
PROJECT_CALENDAR = ScheduleCalendar(
    id="1",
    name="Project 5x8",
    holidays=frozenset({date(2026, 11, 26), date(2026, 12, 25)}),
)
FACTORY_CALENDAR = ScheduleCalendar(id="2", name="Factory 6x8", workdays=frozenset(range(6)))


def sample_schedule() -> Schedule:
    """Two packages: switchgear with float, and a transformer whose ROS it cannot meet."""
    return package_schedule(
        project_code="ALPHA",
        project_name="Synthetic Project Alpha",
        data_date=SCHEDULE_START,
        calendar=PROJECT_CALENDAR,
        other_calendars=(FACTORY_CALENDAR,),
        packages=[
            PackagePlan(
                tag="SWGR-A",
                description="480V switchgear",
                ros_date=date(2027, 6, 30),
                lead_time_days=150,
            ),
            PackagePlan(
                tag="XFMR-1",
                description="Pad-mounted transformer",
                ros_date=date(2027, 3, 1),
                lead_time_days=160,
            ),
        ],
    )
