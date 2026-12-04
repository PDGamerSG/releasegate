"""Email wordings for the scenarios the release rules care about.

* **Note closures**: the engineer confirms in writing that a release-blocking review note
  is closed (SPEC §18 case 3). Some messages only discuss a note without closing it.
* **Early release authorizations**: the owner's representative releases a stated scope for
  a stated period (SPEC §18 case 6). The result can only be ``ready_partial``.
* **Conflicting dates**: an email states a return date for a submittal that differs from
  the transmittal (SPEC §18 case 9).
* **Owner approvals**: on owner-furnished (OFCI) packages the owner's representative
  approves the submittal in writing, alongside the engineer's stamp.

Each scenario type has at least three wordings, so extraction cannot rely on one phrase.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from releasegate_synth.documents.emails import ThreadMessage
from releasegate_synth.registry import SyntheticPerson

NOTE_CLOSED: tuple[str, ...] = (
    "Confirming that review comment {note} on submittal {submittal} Rev {revision} is "
    "closed. The revised sheet {sheet} resolves it.",
    "We have checked the revised {sheet}. Comment {note} from our review of {submittal} "
    "Rev {revision} can be considered resolved, and no further action is needed on it.",
    "Item {note} of our review comments on {submittal} (Rev {revision}) is accepted as "
    "closed on the basis of sheet {sheet}. All other comments remain as stated.",
)

NOTE_NOT_CLOSED: tuple[str, ...] = (
    "We are still reviewing your response to comment {note} on {submittal} Rev {revision}. "
    "Please do not treat it as closed yet.",
    "Sheet {sheet} does not yet address comment {note} on {submittal} Rev {revision}. "
    "The comment remains open.",
    "Comment {note} ({submittal} Rev {revision}) will be discussed at next week's "
    "coordination meeting. No decision has been made.",
)

EARLY_RELEASE: tuple[str, ...] = (
    "On behalf of the Owner, you are authorized to release {scope} of {tag} to manufacture, "
    "effective {start} through {end}. This is a partial release only and is not approval "
    "of the submittal.",
    "Please proceed with fabrication of {scope} only for {tag}. This authorization is valid "
    "from {start} to {end}. The remaining scope stays on hold pending final approval.",
    "The Owner authorizes early release of {tag}, limited to {scope}, for the period "
    "{start} to {end}. Release is at the Contractor's risk.",
)

RETURNED_ON: tuple[str, ...] = (
    "For the record, we returned {submittal} Rev {revision} to you on {returned}, marked "
    '"{disposition}".',
    "Our review of {submittal} Rev {revision} went back to you on {returned} as {disposition}.",
    "{submittal} Rev {revision} was returned on {returned} with the disposition "
    "{disposition}. Please confirm receipt.",
)

OWNER_APPROVAL: tuple[str, ...] = (
    "The Owner has reviewed submittal {submittal} Rev {revision} for {tag} and approves it "
    "for fabrication.",
    "Owner approval: {submittal}, revision {revision}, is accepted on behalf of the Owner. "
    "Proceed once all other conditions of the contract are met.",
    "Please record the Owner's approval of {submittal} Rev {revision} ({tag}). The Owner has "
    "no further comments.",
)

DATE_STYLES: tuple[str, ...] = ("long", "iso", "short")


def format_date(day: date, style: str) -> str:
    if style == "iso":
        return day.isoformat()
    if style == "short":
        return f"{day.day} {day:%b} {day.year}"
    return f"{day:%B} {day.day}, {day.year}"


def _signed(body: str, sender: SyntheticPerson) -> str:
    return f"{body}\n\nRegards,\n{sender.name}\n{sender.title}"


class _Scenario(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    sender: SyntheticPerson
    to: Annotated[tuple[SyntheticPerson, ...], Field(min_length=1)]
    cc: tuple[SyntheticPerson, ...] = ()
    sent: AwareDatetime
    variant: Annotated[int, Field(ge=0, le=2)] = 0

    def _message(self, body: str) -> ThreadMessage:
        return ThreadMessage(
            sender=self.sender,
            to=self.to,
            cc=self.cc,
            sent=self.sent,
            body=_signed(body, self.sender),
        )


class NoteClosureEmail(_Scenario):
    note: Annotated[int, Field(ge=1)]
    submittal: str
    revision: str
    sheet: str
    closes: bool = True
    """False writes a message that discusses the note without closing it."""

    def message(self) -> ThreadMessage:
        templates = NOTE_CLOSED if self.closes else NOTE_NOT_CLOSED
        return self._message(
            templates[self.variant].format(
                note=self.note,
                submittal=self.submittal,
                revision=self.revision,
                sheet=self.sheet,
            )
        )


class EarlyReleaseEmail(_Scenario):
    tag: str
    scope: Annotated[str, Field(min_length=1)]
    """The released portion, for example ``sections 1-2``."""
    start: date
    end: date

    def message(self) -> ThreadMessage:
        style = DATE_STYLES[self.variant]
        return self._message(
            EARLY_RELEASE[self.variant].format(
                tag=self.tag,
                scope=self.scope,
                start=format_date(self.start, style),
                end=format_date(self.end, style),
            )
        )


class ReturnedOnEmail(_Scenario):
    submittal: str
    revision: str
    returned: date
    """The date the email claims. It may differ from the transmittal's date."""
    disposition: str

    def message(self) -> ThreadMessage:
        return self._message(
            RETURNED_ON[self.variant].format(
                submittal=self.submittal,
                revision=self.revision,
                returned=format_date(self.returned, DATE_STYLES[self.variant]),
                disposition=self.disposition,
            )
        )


class OwnerApprovalEmail(_Scenario):
    tag: str
    submittal: str
    revision: str

    def message(self) -> ThreadMessage:
        return self._message(
            OWNER_APPROVAL[self.variant].format(
                tag=self.tag, submittal=self.submittal, revision=self.revision
            )
        )
