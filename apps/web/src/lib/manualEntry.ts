interface ManualNote {
  kind: "note";
  from: string;
  to: string;
  subject: string;
  date: string;
  body: string;
}

export type ManualEntry = ManualNote | { kind: "table"; text: string };

const CRLF = "\r\n";
const encoder = new TextEncoder();

function singleLine(value: string): string {
  return value.replace(/[\r\n]+/g, " ").trim();
}

function base64(bytes: Uint8Array): string {
  return btoa(String.fromCharCode(...bytes));
}

function mailSubject(subject: string): string {
  const text = singleLine(subject);
  if (/^[\x20-\x7e]{0,69}$/.test(text)) return text;

  // Fold RFC 2047 encoded words without splitting a UTF-8 character.
  const words: string[] = [];
  let bytes: number[] = [];
  for (const character of text) {
    const encoded = encoder.encode(character);
    if (bytes.length + encoded.length > 42) {
      words.push("=?UTF-8?B?" + base64(new Uint8Array(bytes)) + "?=");
      bytes = [];
    }
    bytes.push(...encoded);
  }
  words.push("=?UTF-8?B?" + base64(new Uint8Array(bytes)) + "?=");
  return words.join(CRLF + " ");
}

export function toEml(note: ManualNote): string {
  const from = singleLine(note.from);
  const to = singleLine(note.to);
  const headers = [
    "MIME-Version: 1.0",
    "Content-Type: text/plain; charset=utf-8",
    "Content-Transfer-Encoding: base64",
    "Subject: " + mailSubject(note.subject),
  ];
  if (from) headers.push("From: " + from);
  if (to) headers.push("To: " + to);
  if (note.date) {
    // A date input gives only the day. Like the engine's bare as_of date, it means noon
    // UTC, which falls on that day in every time zone from UTC-11 to UTC+11. A "-0000"
    // zone would mark the time as unknown, and the engine then drops the signing date.
    const date = new Date(note.date + "T12:00:00Z");
    headers.push("Date: " + date.toUTCString().replace("GMT", "+0000"));
  }

  const body = encoder.encode(note.body.replace(/\r\n|\r|\n/g, CRLF));
  const lines: string[] = [];
  for (let start = 0; start < body.length; start += 57) {
    lines.push(base64(body.subarray(start, start + 57)));
  }
  return headers.join(CRLF) + CRLF + CRLF + (lines.length ? lines.join(CRLF) + CRLF : "");
}

function tableDelimiter(text: string): "," | "\t" {
  // Use the first row with separators, skipping quoted cells and single-cell titles.
  const tokens = text.matchAll(/(?:^|(?<=[,\t\r\n]))"(?:[^"]|"")*"(?=[,\t\r\n]|$)|[,\t\r\n]/g);
  let sawComma = false;
  for (const [token] of tokens) {
    if (token === "\t") return "\t";
    if (token === ",") sawComma = true;
    if (sawComma && (token === "\r" || token === "\n")) break;
  }
  return ",";
}

export function parseTable(input: string): string[][] {
  const text = input.replace(/^\uFEFF/, "");
  const delimiter = tableDelimiter(text);
  const quotedCell = /"((?:[^"]|"")*)"/y;
  const rows: string[][] = [];
  let row: string[] = [];
  let position = 0;

  function atCellEnd(): boolean {
    const character = text[position];
    return character === undefined || character === delimiter || character === "\r" || character === "\n";
  }

  while (position < text.length || row.length > 0) {
    if (text[position] === '"') {
      quotedCell.lastIndex = position;
      const match = quotedCell.exec(text);
      position = quotedCell.lastIndex;
      if (!match || !atCellEnd()) {
        throw new Error("Check the table’s quotes. Put double quotes around a cell and use two double quotes for a quote inside it.");
      }
      row.push(match[1].replace(/""/g, '"'));
    } else {
      const start = position;
      while (!atCellEnd()) position += 1;
      row.push(text.slice(start, position));
    }

    if (text[position] === delimiter) {
      position += 1;
    } else {
      rows.push(row);
      row = [];
      if (position < text.length) position += text.startsWith(CRLF, position) ? 2 : 1;
    }
  }
  return rows;
}

export function rowsToCsv(rows: readonly (readonly string[])[]): string {
  return rows.map((row) => row.map((cell) => '"' + cell.replace(/"/g, '""') + '"').join(",") + CRLF).join("");
}

export function manualDocument(entry: ManualEntry) {
  if (entry.kind === "note") {
    const { from, to, subject, date, body } = entry;
    if (![from, to, subject, date, body].some((field) => field.trim())) return null;
    return { extension: "eml", mediaType: "message/rfc822", text: toEml(entry) };
  }

  const rows = parseTable(entry.text);
  if (!rows.some((row) => row.some((cell) => cell.trim()))) return null;
  return { extension: "csv", mediaType: "text/csv;charset=utf-8", text: rowsToCsv(rows) };
}
