"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";
import { Search } from "lucide-react";

const NAV_LINKS = [
  { href: "/graph", label: "Graph" },
  { href: "/timeline", label: "Timeline" },
  { href: "/map", label: "Map" },
  { href: "/search", label: "Search" },
  { href: "/insights", label: "Insights" },
  { href: "/hypothesis", label: "Hypothesize" },
];

export default function NavBar() {
  const pathname = usePathname();

  return (
    <nav className="sticky top-0 z-50 border-b border-white/[0.06] bg-background/60 backdrop-blur-2xl shadow-[0_1px_20px_rgba(45,212,191,0.03)]">
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between px-4">
        <Link
          href="/"
          className="text-lg font-semibold tracking-tight text-teal-400 transition-all duration-200 hover:drop-shadow-[0_0_8px_rgba(45,212,191,0.4)]"
        >
          The Epstein Archive
        </Link>

        <div className="flex items-center gap-1">
          {NAV_LINKS.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className={cn(
                "rounded-md px-3 py-1.5 text-sm transition-all duration-200",
                pathname === link.href || pathname.startsWith(link.href + "/")
                  ? "bg-teal-400/10 text-teal-400 shadow-[0_0_10px_rgba(45,212,191,0.1)]"
                  : "text-muted-foreground hover:text-foreground hover:bg-white/[0.03]"
              )}
            >
              {link.label}
            </Link>
          ))}
          <Link
            href="/search"
            className="ml-2 rounded-md p-1.5 text-muted-foreground transition-all duration-200 hover:text-teal-400 hover:bg-teal-400/5"
          >
            <Search className="h-4 w-4" />
          </Link>
        </div>
      </div>
    </nav>
  );
}
