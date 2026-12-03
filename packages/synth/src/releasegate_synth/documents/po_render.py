"""Render a :class:`PurchaseOrder` revision to PDF in one of several layouts."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Flowable, Spacer, Table, TableStyle

from releasegate_core.catalog import load_catalog
from releasegate_core.enums import PackageType
from releasegate_synth.documents.pdf import (
    HELVETICA,
    TIMES,
    Styles,
    available_width,
    render_pdf,
)
from releasegate_synth.documents.po import POLayout, POStatus, PurchaseOrder

STATUS_WORDS: dict[POStatus, str] = {
    POStatus.EXECUTED: "Executed",
    POStatus.UNSIGNED: "Issued unsigned",
    POStatus.ON_HOLD: "On hold",
    POStatus.CANCELLED: "Cancelled",
}


def money(amount: Decimal, currency: str) -> str:
    return f"{currency} {amount:,.2f}"


def quantity(value: Decimal) -> str:
    return f"{value.normalize():f}"


def _iso(day: date) -> str:
    return day.isoformat()


# --- Layout A ---------------------------------------------------------------------------


def _layout_a(order: PurchaseOrder) -> bytes:
    styles = Styles(HELVETICA, base_size=8.5)
    width = available_width(LETTER)
    story: list[Flowable] = []

    title = Table(
        [
            [
                styles.para(order.buyer_org.name, size=14, bold=True),
                styles.para("PURCHASE ORDER", size=16, bold=True, align=TA_RIGHT),
            ],
            [
                styles.para(f"{order.buyer_org.city} | {order.buyer_org.domain}", size=8),
                styles.para(f"Revision {order.revision}", size=11, bold=True, align=TA_RIGHT),
            ],
        ],
        colWidths=[width * 0.6, width * 0.4],
    )
    story += [title, Spacer(1, 4 * mm)]

    if order.status is not POStatus.EXECUTED:
        banner = {
            POStatus.UNSIGNED: "UNSIGNED - NOT EXECUTED - FOR REVIEW ONLY",
            POStatus.ON_HOLD: f"ON HOLD: {order.status_reason}",
            POStatus.CANCELLED: f"CANCELLED: {order.status_reason}",
        }[order.status]
        story += [
            styles.para(banner, size=11, bold=True, color=colors.HexColor("#B00020")),
            Spacer(1, 3 * mm),
        ]

    header_rows = [
        ["PO Number", order.po_number, "Revision", str(order.revision)],
        ["Date issued", _iso(order.issued), "Status", STATUS_WORDS[order.status]],
        ["Project", f"{order.project_code} - {order.project_name}", "Site", order.site],
        [
            "Package",
            f"{order.package_tag} - {order.package_title}",
            "Required on site",
            _iso(order.required_on_site) if order.required_on_site else "See schedule",
        ],
    ]
    if order.ofci:
        header_rows.append(["Supply", "Owner-furnished, contractor-installed (OFCI)", "", ""])
    q = width / 8
    story += [
        styles.grid_table(header_rows, [q * 1.3, q * 3.2, q * 1.3, q * 2.2], header=False),
        Spacer(1, 4 * mm),
    ]

    parties = [
        ["Vendor", "Buyer contact"],
        [
            f"{order.vendor.name}\n{order.vendor.city}\nAttn: {order.vendor_contact.name}, "
            f"{order.vendor_contact.title}\n{order.vendor_contact.email}",
            f"{order.buyer.name}, {order.buyer.title}\n{order.buyer.email}",
        ],
    ]
    story += [styles.grid_table(parties, [width / 2, width / 2]), Spacer(1, 4 * mm)]

    story.append(styles.para("Revision history", size=10, bold=True, space_after=2))
    history = [["Rev", "Date", "Description", "Status"]] + [
        [str(e.revision), _iso(e.issued), e.description, STATUS_WORDS[e.status]]
        for e in order.history
    ]
    story += [
        styles.grid_table(history, [q * 0.6, q * 1.3, q * 4.6, q * 1.5]),
        Spacer(1, 4 * mm),
    ]

    story.append(styles.para("Line items", size=10, bold=True, space_after=2))
    lines = [["Line", "Description", "Qty", "Unit", "Unit price", "Extended"]] + [
        [
            str(line.line),
            line.description,
            quantity(line.quantity),
            line.unit,
            money(line.unit_price, order.currency),
            money(line.extended, order.currency),
        ]
        for line in order.lines
    ]
    lines.append(["", "Order total", "", "", "", money(order.total, order.currency)])
    story += [
        styles.grid_table(lines, [q * 0.6, q * 3.4, q * 0.6, q * 0.6, q * 1.4, q * 1.4]),
        Spacer(1, 4 * mm),
    ]

    story.append(
        styles.para(
            f"Technical requirements - {order.package_type.value}",
            size=10,
            bold=True,
            space_after=2,
        )
    )
    requirements = [["Attribute", "Requirement"]] + [
        [order.label_for(a), a.value] for a in order.attributes
    ]
    story += [styles.grid_table(requirements, [q * 2.6, q * 5.4]), Spacer(1, 4 * mm)]

    if order.change_summary:
        story.append(
            styles.para(f"Changes in revision {order.revision}", size=10, bold=True, space_after=2)
        )
        story += [styles.para(f"- {change}") for change in order.change_summary]
        story.append(Spacer(1, 4 * mm))

    story.append(styles.para("Terms", size=10, bold=True, space_after=2))
    story += [styles.para(f"{n}. {term}") for n, term in enumerate(order.terms, start=1)]
    story.append(Spacer(1, 6 * mm))

    if order.signed_by is not None and order.signed_on is not None:
        signature = (
            f"Authorized signature: /s/ {order.signed_by.name}, {order.signed_by.title}, "
            f"signed {_iso(order.signed_on)}"
        )
    else:
        signature = "Authorized signature: ______________________  (not signed)"
    story.append(styles.para(signature, size=9, bold=True))

    return render_pdf(
        story,
        title=f"Purchase Order {order.po_number} Rev {order.revision}",
        author=order.buyer_org.name,
        subject=f"Synthetic purchase order for {order.package_tag}",
        page_size=LETTER,
        fonts=HELVETICA,
        decorate=_stamp_status(order),
    )


def _stamp_status(order: PurchaseOrder) -> Callable[[Canvas, int], None] | None:
    """Draw a large diagonal status word on holds and cancellations."""
    if order.status not in {POStatus.ON_HOLD, POStatus.CANCELLED}:
        return None
    word = "ON HOLD" if order.status is POStatus.ON_HOLD else "CANCELLED"

    def decorate(canvas: Canvas, page: int) -> None:
        canvas.saveState()
        canvas.setFillColor(colors.Color(0.75, 0.1, 0.1, alpha=0.18))
        canvas.setFont("Helvetica-Bold", 64)
        canvas.translate(LETTER[0] / 2, LETTER[1] / 2)
        canvas.rotate(35)
        canvas.drawCentredString(0, 0, word)
        canvas.restoreState()

    return decorate


# --- Layout B ---------------------------------------------------------------------------


def long_date(day: date) -> str:
    return f"{day:%B} {day.day}, {day.year}"


def _b_label(order: PurchaseOrder, key: str) -> str:
    """A synonym unique to this attribute, so layout B reads differently from layout A."""
    catalog = load_catalog(order.package_type)
    spec = catalog.get(key)
    for synonym in spec.synonyms:
        owners = catalog.match_label(synonym)
        if len(synonym) > 4 and [o.key for o in owners] == [key]:
            return _capitalize(synonym)
    return spec.label


ACRONYMS: dict[str, str] = {
    "o&m": "O&M",
    "om": "O&M",
    "kva": "kVA",
    "kw": "kW",
    "ul": "UL",
    "nema": "NEMA",
    "hv": "HV",
    "lv": "LV",
    "aic": "AIC",
    "kaic": "kAIC",
    "sccr": "SCCR",
    "wcr": "WCR",
    "bcms": "BCMS",
    "ups": "UPS",
    "epa": "EPA",
    "bil": "BIL",
    "hz": "Hz",
}


def _capitalize(label: str) -> str:
    words = [ACRONYMS.get(word, word) for word in label.split(" ")]
    first = words[0]
    words[0] = first if first in ACRONYMS.values() else first[0].upper() + first[1:]
    return " ".join(words)


def _b_data_rows(order: PurchaseOrder) -> list[list[str]]:
    """Schedule A rows. A breaker's frame and trip share one row, as on many real forms."""
    rows: list[list[str]] = []
    keys = {a.key for a in order.attributes}
    combine = {"main_breaker_frame", "main_breaker_trip"} <= keys and all(
        order.attribute(k).label is None for k in ("main_breaker_frame", "main_breaker_trip")
    )
    for attribute in order.attributes:
        if combine and attribute.key == "main_breaker_trip":
            continue
        if combine and attribute.key == "main_breaker_frame":
            trip = order.attribute("main_breaker_trip")
            rows.append(["Main circuit breaker", f"{attribute.value} / {trip.value}"])
            continue
        if attribute.label is not None or order.package_type is PackageType.OTHER:
            label = order.label_for(attribute)
        else:
            label = _b_label(order, attribute.key)
        rows.append([label, attribute.value])
    return rows


def _layout_b(order: PurchaseOrder) -> bytes:
    styles = Styles(TIMES, base_size=10)
    width = available_width(A4, margins_mm=20)
    story: list[Flowable] = [
        styles.para(order.buyer_org.name.upper(), size=13, bold=True, align=TA_CENTER),
        styles.para(order.buyer_org.city, size=9, align=TA_CENTER, space_after=6),
        styles.para(
            "PURCHASE ORDER" if order.revision == 0 else "PURCHASE ORDER AMENDMENT",
            size=12,
            bold=True,
            align=TA_CENTER,
            space_after=8,
        ),
    ]
    reference = (
        f"Order No. {order.po_number}     Amendment No. {order.revision:02d}     "
        f"Dated {long_date(order.issued)}"
    )
    story += [styles.para(reference, bold=True, align=TA_CENTER), Spacer(1, 4 * mm)]

    notices = {
        POStatus.UNSIGNED: "DRAFT - NOT EXECUTED BY BUYER",
        POStatus.ON_HOLD: f"NOTICE OF HOLD. {order.status_reason}",
        POStatus.CANCELLED: f"NOTICE OF CANCELLATION. {order.status_reason}",
    }
    if order.status in notices:
        story += [
            styles.para(notices[order.status], size=11, bold=True, align=TA_CENTER),
            Spacer(1, 4 * mm),
        ]

    parties = [
        ["Seller:", order.vendor.name],
        ["Seller's representative:", f"{order.vendor_contact.name} ({order.vendor_contact.email})"],
        ["Buyer's representative:", f"{order.buyer.name}, {order.buyer.title}"],
        ["Project:", f"{order.project_name}, {order.site}"],
        ["Equipment:", f"{order.package_tag}: {order.package_title}"],
    ]
    if order.required_on_site is not None:
        parties.append(["Delivery required by:", long_date(order.required_on_site)])
    if order.ofci:
        parties.append(["Supply basis:", "Owner furnished, installed by contractor (OFCI)"])
    story += [_plain_table(styles, parties, [width * 0.3, width * 0.7]), Spacer(1, 5 * mm)]

    if order.revision > 0:
        story.append(
            styles.para(
                f"This Amendment No. {order.revision:02d} modifies the Order as follows:",
                space_after=3,
            )
        )
        changes = order.change_summary or [order.history[-1].description]
        story += [styles.para(f"({n}) {change}") for n, change in enumerate(changes, start=1)]
        story.append(Spacer(1, 5 * mm))

    story.append(styles.para("SCHEDULE A - EQUIPMENT DATA", bold=True, space_after=3))
    story += [
        _plain_table(styles, _b_data_rows(order), [width * 0.35, width * 0.65], rules=True),
        Spacer(1, 5 * mm),
    ]

    story.append(styles.para("SCHEDULE B - PRICE", bold=True, space_after=3))
    prices = [["Item", "Description", "Quantity", "Amount"]] + [
        [
            f"{line.line:02d}",
            line.description,
            f"{quantity(line.quantity)} {line.unit}",
            money(line.extended, order.currency),
        ]
        for line in order.lines
    ]
    prices.append(["", "Total order value", "", money(order.total, order.currency)])
    story += [
        styles.grid_table(prices, [width * 0.1, width * 0.5, width * 0.15, width * 0.25]),
        Spacer(1, 5 * mm),
    ]

    story.append(styles.para("AMENDMENT RECORD", bold=True, space_after=3))
    record = [
        [
            f"Amendment {entry.revision:02d}",
            long_date(entry.issued),
            entry.description,
            STATUS_WORDS[entry.status],
        ]
        for entry in order.history
    ]
    story += [
        _plain_table(
            styles, record, [width * 0.17, width * 0.2, width * 0.45, width * 0.18], rules=True
        ),
        Spacer(1, 5 * mm),
    ]

    story.append(styles.para("GENERAL CONDITIONS", bold=True, space_after=3))
    story += [styles.para(f"{n}. {term}", size=9) for n, term in enumerate(order.terms, start=1)]
    story.append(Spacer(1, 8 * mm))

    story.append(styles.para("ACCEPTED AND AGREED FOR BUYER", bold=True, space_after=3))
    if order.signed_by is not None and order.signed_on is not None:
        signature = [
            ["By:", f"/s/ {order.signed_by.name}"],
            ["Title:", order.signed_by.title],
            ["Date:", long_date(order.signed_on)],
        ]
    else:
        signature = [
            ["By:", "____________________ (unsigned draft)"],
            ["Title:", ""],
            ["Date:", ""],
        ]
    story.append(_plain_table(styles, signature, [width * 0.12, width * 0.6]))

    return render_pdf(
        story,
        title=f"Order {order.po_number} Amendment {order.revision:02d}",
        author=order.buyer_org.name,
        subject=f"Synthetic purchase order amendment for {order.package_tag}",
        page_size=A4,
        fonts=TIMES,
        margins_mm=20,
    )


def _plain_table(
    styles: Styles, rows: list[list[str]], widths: list[float], *, rules: bool = False
) -> Table:
    """Borderless label and value rows, optionally with thin rules between them."""
    table = styles.grid_table(rows, widths, header=False, grid=False)
    if rules:
        table.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.25, colors.grey)]))
    return table


RENDERERS: dict[POLayout, Callable[[PurchaseOrder], bytes]] = {
    POLayout.A: _layout_a,
    POLayout.B: _layout_b,
}


def render_po(order: PurchaseOrder, layout: POLayout = POLayout.A) -> bytes:
    """Render one PO revision. Same order and layout, same bytes."""
    return RENDERERS[layout](order)
