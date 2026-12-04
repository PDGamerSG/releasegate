# 0003 · Index cited documents across the project

- **Status** Accepted
- **Date** 2026-12-05
- **Backlog item** RG-125

## Context

A buyer who starts with a filename, quoted value, or rule currently has to guess the equipment package before opening the source. The deployed preview already has a document registry and a package evidence viewer.

## Product evidence

| Primary source | What the workflow supports | Application to ReleaseGate |
|---|---|---|
| [Autodesk · Process Submittal Items](https://help.autodesk.com/cloudhelp/ENG/Build-Submittals/files/work-submittals/Process_Submittal.html) | The Reference Section links a submittal to project material such as files and sheets. | Provide a project-level index that opens the source in the context of the package that cited it. |
| [Procore · Export the Submittals Log](https://v2.support.procore.com/product-manuals/submittals-project/tutorials/export-the-submittals-log/) | The export follows the active search, filters, and sort. | Build later exports from the visible result set. |
| [Autodesk · Export Submittal Items](https://help.autodesk.com/cloudhelp/ENG/Build-Submittals/files/work-submittals/Export_Submittals.html) | The export can include filtered items and source references. | Include source links when an export contains decisions or hand-offs. |

This was a targeted public-documentation scan using web search on 5 December 2026. Queries included `site:support.procore.com submittals register download export PDF log approver ball in court Procore`, `site:help.autodesk.com Autodesk Build submittals activity log items document references due date export report`, and `site:oracle.com Primavera Cloud schedule calendar due dates milestones export construction lookahead`. The table records the opened sources used in the decision. The sources describe workflows, and their suitability for this preview is a product judgment.

## Decision

Build the register from the document citations already present in the readiness and window envelopes. Check each document hash and preview location before publishing its link. Reuse the package evidence viewer to open the cited region.

## Options considered

- A full project file manager would depend on the document API and file storage.
- Package-local search would help on one package. Shared project documents need cross-package references.

## Evaluation

Check quote and package filters together, verify empty search results, and follow PDF, spreadsheet, and email citations to their packages. Review exact source links when new preview documents are added.
