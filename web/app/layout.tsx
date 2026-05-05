import type { Metadata } from "next";
import { Inter, Lora } from "next/font/google";
import NavBar from "@/components/NavBar";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-inter",
});

const lora = Lora({
  subsets: ["latin"],
  variable: "--font-lora",
});

export const metadata: Metadata = {
  title: "The Epstein Archive",
  description:
    "Public investigative knowledge graph over every publicly-released Jeffrey Epstein document.",
  robots: {
    index: true,
    follow: true,
  },
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark">
      <head>
        <meta name="robots" content="noai, noimageai" />
      </head>
      <body
        className={`${inter.variable} ${lora.variable} font-sans antialiased bg-background text-foreground min-h-screen`}
      >
        <NavBar />
        <main>{children}</main>
      </body>
    </html>
  );
}
