export function rowsToCsv(rows: readonly (readonly string[])[]): string {
  return rows
    .map((row) => row.map((cell) => '"' + cell.replace(/"/g, '""') + '"').join(",") + "\r\n")
    .join("");
}
