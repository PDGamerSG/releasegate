import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";

/*
  The synthetic document corpus, read at build time from each project's manifest
  (`releasegate-manifest/1`). Only manifests are read: labels and answer keys live in
  other folders and the web app never opens them.
*/

export type FileFamily = "PDF" | "Email" | "Spreadsheet" | "Schedule" | "Photo";

export const FILE_FAMILIES: FileFamily[] = ["PDF", "Email", "Spreadsheet", "Schedule", "Photo"];

const FAMILY_BY_EXTENSION: Record<string, FileFamily> = {
  pdf: "PDF",
  eml: "Email",
  msg: "Email",
  xlsx: "Spreadsheet",
  csv: "Spreadsheet",
  xer: "Schedule",
  xml: "Schedule",
  jpg: "Photo",
  jpeg: "Photo",
  png: "Photo",
};

/** The split each project belongs to (docs/DATA.md). */
export const SPLIT: Record<string, "dev" | "calibration" | "held-out"> = {
  ALPHA: "dev",
  BETA: "dev",
  DELTA: "dev",
  GAMMA: "calibration",
  EPSILON: "calibration",
  ZETA: "held-out",
};

interface ManifestFile {
  path: string;
  sha256: string;
  bytes: number;
}

interface Manifest {
  schema: string;
  project: string;
  synthetic: boolean;
  as_of: string;
  files: ManifestFile[];
}

export interface ProjectCorpus {
  project: string;
  split: "dev" | "calibration" | "held-out";
  files: number;
  bytes: number;
  packages: number;
  byFamily: Record<FileFamily, number>;
}

const ROOT = path.join(process.cwd(), "..", "..", "data", "synthetic");

function familyOf(file: string): FileFamily | null {
  const ext = file.split(".").pop()?.toLowerCase() ?? "";
  return FAMILY_BY_EXTENSION[ext] ?? null;
}

function readCorpus(): ProjectCorpus[] {
  const projects = readdirSync(ROOT, { withFileTypes: true })
    .filter((d) => d.isDirectory())
    .map((d) => d.name)
    .sort();
  return projects.flatMap((project) => {
    let manifest: Manifest;
    try {
      manifest = JSON.parse(readFileSync(path.join(ROOT, project, "manifest.json"), "utf8")) as Manifest;
    } catch {
      return [];
    }
    const byFamily = Object.fromEntries(FILE_FAMILIES.map((f) => [f, 0])) as Record<FileFamily, number>;
    const packages = new Set<string>();
    for (const file of manifest.files) {
      const family = familyOf(file.path);
      if (family) byFamily[family] += 1;
      const folder = file.path.split("/")[0];
      if (folder !== "project" && file.path.includes("/")) packages.add(folder);
    }
    return [
      {
        project: manifest.project,
        split: SPLIT[manifest.project] ?? "dev",
        files: manifest.files.length,
        bytes: manifest.files.reduce((sum, f) => sum + f.bytes, 0),
        packages: packages.size,
        byFamily,
      },
    ];
  });
}

/** Corpus figures per project, read once at build time. */
export const corpus: ProjectCorpus[] = readCorpus();
