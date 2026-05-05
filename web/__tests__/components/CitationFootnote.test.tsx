import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import CitationFootnote from "@/components/CitationFootnote";

describe("CitationFootnote", () => {
  it("renders footnote index", () => {
    render(
      <CitationFootnote index={1} docId="doc-123" />
    );
    expect(screen.getByText("[1]")).toBeInTheDocument();
  });

  it("links to the document page", () => {
    render(
      <CitationFootnote index={3} docId="abc-456" page={5} />
    );
    const link = screen.getByText("[3]");
    expect(link).toHaveAttribute("href", "/doc/abc-456#page-5");
  });

  it("includes char offset in link when provided", () => {
    render(
      <CitationFootnote index={2} docId="doc-789" page={10} charStart={500} />
    );
    const link = screen.getByText("[2]");
    expect(link).toHaveAttribute("href", "/doc/doc-789#page-10-char-500");
  });

  it("links to doc without page when no page provided", () => {
    render(
      <CitationFootnote index={1} docId="doc-000" />
    );
    const link = screen.getByText("[1]");
    expect(link).toHaveAttribute("href", "/doc/doc-000");
  });
});
