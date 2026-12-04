"""Email ingestion: ``.eml`` and ``.msg`` messages, their new text, attachments and threads.

Named ``mail`` rather than ``email`` so it never shadows the standard library package.
"""

from releasegate_docai.mail.headers import has_reply_prefix, read_date, thread_subject
from releasegate_docai.mail.models import (
    BodySource,
    MailAddress,
    MailAttachment,
    MailBody,
    MailError,
    MailFormat,
    MailMessage,
)
from releasegate_docai.mail.quotes import new_spans

__all__ = [
    "BodySource",
    "MailAddress",
    "MailAttachment",
    "MailBody",
    "MailError",
    "MailFormat",
    "MailMessage",
    "has_reply_prefix",
    "new_spans",
    "read_date",
    "thread_subject",
]
