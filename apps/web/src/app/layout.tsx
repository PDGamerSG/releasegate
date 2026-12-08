import type { Metadata, Viewport } from "next";
import { Geist_Mono, Inter, Newsreader } from "next/font/google";
import "./globals.css";

// Inter with its optical size axis: the display cut is used at headline sizes.
const inter = Inter({
  variable: "--font-inter",
  subsets: ["latin"],
  axes: ["opsz"],
  display: "swap",
});

// Newsreader for display headlines: a drawing-office serif with an optical size axis.
const newsreader = Newsreader({
  variable: "--font-newsreader",
  subsets: ["latin"],
  axes: ["opsz"],
  style: ["normal"],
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
  themeColor: "#f4f4f1",
};

// Sets the saved theme before first paint, so the page never flashes the wrong one.
// Light is the default; the key changed with the light redesign so earlier dark choices reset once.
const themeScript = `try{var t=localStorage.getItem("rg-theme-2");document.documentElement.dataset.theme=t==="light"||t==="dark"?t:"light"}catch(e){document.documentElement.dataset.theme="light"}`;

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="en"
      data-theme="light"
      suppressHydrationWarning
      className={`${inter.variable} ${newsreader.variable} ${geistMono.variable} h-full`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
      </head>
      <body className="min-h-full">{children}</body>
    </html>
  );
}
