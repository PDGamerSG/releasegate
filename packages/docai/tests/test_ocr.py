"""The Tesseract wrapper: TSV parsing, line splitting, and staying off when told to."""

from __future__ import annotations

import pytest

from releasegate_docai import ocr

HEADER = (
    "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"
)


def _row(block: int, line: int, word: int, left: int, width: int, conf: float, text: str) -> str:
    return f"5\t1\t{block}\t1\t{line}\t{word}\t{left}\t100\t{width}\t30\t{conf}\t{text}"


def test_words_keep_their_boxes_and_confidence_and_rejects_are_dropped() -> None:
    tsv = "\n".join(
        [
            HEADER,
            "1\t1\t0\t0\t0\t0\t0\t0\t2550\t3300\t-1\t",
            _row(1, 1, 1, 100, 80, 96.5, "Main"),
            _row(1, 1, 2, 190, 60, 91.0, "bus"),
            _row(1, 1, 3, 260, 10, -1, "~"),
        ]
    )
    words = ocr.parse_tsv(tsv)
    assert [(w.text, w.left, w.width, round(w.confidence, 3)) for w in words] == [
        ("Main", 100, 80, 0.965),
        ("bus", 190, 60, 0.91),
    ]
    assert words[0].line == words[1].line


def test_a_wide_gap_splits_a_line_into_its_own_block() -> None:
    gap = int(ocr.COLUMN_GAP * 30) + 10
    tsv = "\n".join(
        [
            HEADER,
            _row(1, 1, 1, 100, 80, 95, "Revision"),
            _row(1, 1, 2, 190, 20, 95, "A"),
            _row(1, 1, 3, 210 + gap, 60, 95, "SHOP"),
            _row(1, 2, 1, 100, 60, 95, "Date"),
        ]
    )
    words = ocr.parse_tsv(tsv)
    assert [w.line for w in words] == [0, 0, 1, 2]
    assert [w.block for w in words] == [0, 0, 1, 2]


def test_ocr_off_means_no_binary_and_no_words(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RG_OCR", "off")
    assert ocr.tesseract_path() is None
    assert not ocr.ocr_available()
    assert ocr.recognize(b"\x89PNG") == []


def test_a_named_binary_that_does_not_exist_turns_ocr_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RG_OCR", raising=False)
    monkeypatch.setenv("RG_TESSERACT", "/nonexistent/tesseract")
    assert ocr.tesseract_path() is None


def test_a_failed_reading_is_not_cached(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[bytes] = []

    def fake(png: bytes) -> list[ocr.OcrWord]:
        calls.append(png)
        return []

    monkeypatch.setattr(ocr, "recognize", fake)
    assert ocr.recognize_page("f" * 64, 1, 300, lambda: b"one") == []
    assert ocr.recognize_page("f" * 64, 1, 300, lambda: b"two") == []
    assert calls == [b"one", b"two"]


def _word(text: str, confidence: float, left: int = 100, width: int = 60) -> ocr.OcrWord:
    return ocr.OcrWord(
        left=left,
        top=200,
        width=width,
        height=20,
        text=text,
        confidence=confidence,
        block=0,
        line=0,
    )


def test_an_agreeing_second_reading_raises_confidence() -> None:
    (merged,) = ocr.merge_agreeing([_word("3125", 0.63)], [_word("3125", 0.91, left=102)])
    assert merged.text == "3125"
    assert merged.confidence == 0.91
    assert (merged.left, merged.width) == (100, 60)


@pytest.mark.parametrize(
    "second",
    [
        [_word("3126", 0.99)],  # different text
        [_word("3125", 0.99, left=400)],  # different place
        [_word("3125", 0.40)],  # less certain
        [],  # nothing read
    ],
    ids=["other-text", "other-box", "lower", "empty"],
)
def test_a_disagreeing_second_reading_changes_nothing(second: list[ocr.OcrWord]) -> None:
    first = _word("3125", 0.63)
    assert ocr.merge_agreeing([first], second) == [first]


def test_a_failed_second_reading_keeps_the_first(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def fake(binary: str, png: bytes, psm: str) -> list[ocr.OcrWord] | None:
        calls.append(psm)
        return [_word("3125", 0.63)] if psm == ocr.PRIMARY_PSM else None

    monkeypatch.setattr(ocr, "tesseract_path", lambda: "tesseract")
    monkeypatch.setattr(ocr, "_run", fake)
    assert ocr.recognize(b"png") == [_word("3125", 0.63)]
    assert calls == [ocr.PRIMARY_PSM, ocr.AGREEMENT_PSM]
