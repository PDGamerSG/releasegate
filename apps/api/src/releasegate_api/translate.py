"""Machine translation of hand-off wording into Indian languages (``/v1/translate``).

A hand-off names who must act, why, the evidence that would settle it, and a draft
question. The person who must act may read another language better than English, so the
web app can show that wording in one of ten Indian languages through Sarvam.

The English text stays the record. Every answer is labelled machine translation, and
code checks that each number, date and tag of the English text (``4000``, ``SWGR-A``,
``PO-ALPHA-1001``) appears unchanged in the translation. A text that loses one is
marked ``intact: false`` with the missing values, so the reader knows to check it.
Quotes from documents are never translated.

Without ``RG_SARVAM_API_KEY`` the routes answer 503 ``translation-unavailable``.
"""

from __future__ import annotations

import asyncio
import re
import unicodedata
from collections import Counter
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, field_validator

from releasegate_api.problems import ProblemError
from releasegate_api.resources import Resources, get_resources
from releasegate_api.sarvam import (
    MAX_INPUT,
    SarvamClient,
    TranslationRefusedError,
    TranslationUnavailableError,
)

router = APIRouter(prefix="/translate", tags=["translate"])

UNAVAILABLE = "translation-unavailable"

Language = Literal[
    "bn-IN", "gu-IN", "hi-IN", "kn-IN", "ml-IN", "mr-IN", "od-IN", "pa-IN", "ta-IN", "te-IN"
]

LANGUAGES: dict[Language, tuple[str, str]] = {
    "bn-IN": ("Bengali", "বাংলা"),
    "gu-IN": ("Gujarati", "ગુજરાતી"),
    "hi-IN": ("Hindi", "हिन्दी"),
    "kn-IN": ("Kannada", "ಕನ್ನಡ"),
    "ml-IN": ("Malayalam", "മലയാളം"),
    "mr-IN": ("Marathi", "मराठी"),
    "od-IN": ("Odia", "ଓଡ଼ିଆ"),
    "pa-IN": ("Punjabi", "ਪੰਜਾਬੀ"),
    "ta-IN": ("Tamil", "தமிழ்"),
    "te-IN": ("Telugu", "తెలుగు"),
}
"""The languages ``mayura:v1`` translates English into, with English and native names."""

NOTICE = (
    "Machine translation by Sarvam. The English text is the record: check numbers, "
    "dates and tags against it before acting."
)

_TOKEN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9./:-]*[A-Za-z0-9])?")
_CODE = re.compile(r"[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+")


def protected_values(text: str) -> Counter[str]:
    """Values a translation must keep exactly: any token with a digit, and tags such as
    ``SWGR-A`` or ``PO-ALPHA-1001``. Counted, so a repeated value must stay repeated."""
    tokens = _TOKEN.findall(unicodedata.normalize("NFKC", text))
    return Counter(t for t in tokens if any(c.isdigit() for c in t) or _CODE.fullmatch(t))


def missing_values(source: str, translated: str) -> list[str]:
    """Protected values of ``source`` that ``translated`` lost or changed, in order."""
    kept = protected_values(translated)
    need = protected_values(source)
    return [value for value, count in need.items() if kept[value] < count]


class LanguageInfo(BaseModel):
    code: Language
    name: str
    native: str


class SourceText(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(
        pattern=r"^[a-z][a-z_]{0,39}$", description="Caller's name for the text, e.g. reason."
    )
    text: str = Field(min_length=1, max_length=MAX_INPUT)


class TranslateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target: Language
    texts: list[SourceText] = Field(min_length=1, max_length=6)

    @field_validator("texts")
    @classmethod
    def _unique_keys(cls, texts: list[SourceText]) -> list[SourceText]:
        keys = [t.key for t in texts]
        if len(set(keys)) != len(keys):
            raise ValueError("each text needs its own key")
        return texts


class TranslatedText(BaseModel):
    key: str
    source: str = Field(description="The English text, unchanged. It stays the record.")
    text: str = Field(description="The machine translation.")
    intact: bool = Field(description="Every number, date and tag of the source is in the text.")
    missing: list[str] = Field(description="Values of the source the translation lost.")


class TranslationResult(BaseModel):
    target: Language
    language: str
    native: str
    provider: Literal["sarvam"] = "sarvam"
    model: str
    machine_translation: Literal[True] = True
    notice: str = NOTICE
    texts: list[TranslatedText]


def _translator(resources: Annotated[Resources, Depends(get_resources)]) -> SarvamClient:
    if resources.translator is None:
        raise ProblemError(503, UNAVAILABLE, "No translation service is configured on this server.")
    return resources.translator


Translator = Annotated[SarvamClient, Depends(_translator)]


@router.get("/languages", summary="Languages hand-offs can be translated into")
def languages(_: Translator) -> list[LanguageInfo]:
    return [LanguageInfo(code=code, name=n, native=v) for code, (n, v) in LANGUAGES.items()]


@router.post(
    "",
    summary="Translate hand-off wording into an Indian language",
    description="Machine translation of short English texts through Sarvam. Each text "
    "comes back beside its English source, with `intact: false` and the `missing` values "
    "when a number, date or tag did not survive. Send hand-off wording only, never quotes.",
)
async def translate(request: TranslateRequest, translator: Translator) -> TranslationResult:
    try:
        done = await asyncio.gather(
            *(translator.translate(t.text, request.target) for t in request.texts)
        )
    except TranslationUnavailableError as error:
        raise ProblemError(503, UNAVAILABLE, str(error)) from error
    except TranslationRefusedError as error:
        raise ProblemError(502, "translation-error", str(error)) from error
    name, native = LANGUAGES[request.target]
    texts: list[TranslatedText] = []
    for source, translation in zip(request.texts, done, strict=True):
        missing = missing_values(source.text, translation.text)
        texts.append(
            TranslatedText(
                key=source.key,
                source=source.text,
                text=translation.text,
                intact=not missing,
                missing=missing,
            )
        )
    return TranslationResult(
        target=request.target, language=name, native=native, model=translator.model, texts=texts
    )
