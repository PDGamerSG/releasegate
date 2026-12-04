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
from releasegate_docai.mail.read import MAX_ATTACHMENT_DEPTH, parse_eml, parse_mail, parse_msg
from releasegate_docai.mail.threads import Thread, build_threads

__all__ = [
    "MAX_ATTACHMENT_DEPTH",
    "BodySource",
    "MailAddress",
    "MailAttachment",
    "MailBody",
    "MailError",
    "MailFormat",
    "MailMessage",
    "Thread",
    "build_threads",
    "has_reply_prefix",
    "new_spans",
    "parse_eml",
    "parse_mail",
    "parse_msg",
    "read_date",
    "thread_subject",
]
