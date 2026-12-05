import type { Metadata } from "next";
import { PageHeader } from "@/components/app/Status";
import { CalendarAgenda } from "@/components/calendar/CalendarAgenda";
import { snapshotCalendar } from "@/lib/calendar";

export const metadata: Metadata = { title: "Calendar" };

export default function CalendarPage() {
  return (
    <>
      <PageHeader
        title="Release calendar"
        lead="Every hand-off due date and every package's latest and optimistic release dates, in date order, each cited to its source documents. Download it as an .ics file, or subscribe so your calendar follows each new run."
      />
      <CalendarAgenda calendar={snapshotCalendar()} />
    </>
  );
}
