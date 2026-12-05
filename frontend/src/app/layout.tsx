import type { Metadata, Viewport } from "next";
import { Bricolage_Grotesque, Geist, Geist_Mono } from "next/font/google";
import "./globals.css";
import { StudioShell } from "@/components/StudioShell";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

const bricolage = Bricolage_Grotesque({
  variable: "--font-bricolage",
  subsets: ["latin"],
  weight: ["500", "600", "700", "800"],
});

export const metadata: Metadata = {
  title: {
    default: "Anand Film Production · AI video studio",
    template: "%s · Anand Film Production",
  },
  description:
    "Anand Film Production: an autonomous AI film studio that researches, writes, casts, voices, animates, scores and edits videos for YouTube and Instagram.",
  applicationName: "Anand Film Production",
  openGraph: {
    title: "Anand Film Production",
    description: "From an idea to a finished, edited video: written, voiced, animated and scored by AI.",
    type: "website",
  },
};

export const viewport: Viewport = {
  themeColor: "#0e0f13",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`dark ${geistSans.variable} ${geistMono.variable} ${bricolage.variable} h-full antialiased`}
    >
      <body className="min-h-full bg-background text-foreground">
        <StudioShell>{children}</StudioShell>
      </body>
    </html>
  );
}
