import type { Metadata, Viewport } from "next";
import { Geist_Mono, Inter } from "next/font/google";
import "./globals.css";

// Inter with its optical size axis: the display cut is used at headline sizes.
const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
  axes: ["opsz"],
  display: "swap",
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
  display: "swap",
});

export const metadata: Metadata = {
  title: {
    default: "ReleaseGate: release long-lead electrical equipment with proof",
    template: "%s | ReleaseGate",
  },
  description:
    "ReleaseGate reads purchase orders, stamped submittals, authority letters, quotes and schedules, then says whether each equipment package can be released to the factory today, with a citation for every reason.",
};

export const viewport: Viewport = {
  themeColor: "#1c2024",
};

// Sets the saved theme before first paint, so the page never flashes the wrong one.
const themeScript = `try{var t=localStorage.getItem("rg-theme");document.documentElement.dataset.theme=t==="light"||t==="dark"?t:"dark"}catch(e){document.documentElement.dataset.theme="dark"}`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      data-theme="dark"
      suppressHydrationWarning
      className={`${inter.variable} ${geistMono.variable} h-full`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body className="min-h-full">{children}</body>
    </html>
  );
}
