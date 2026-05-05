import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import EntityCard from "@/components/EntityCard";
import type { Entity } from "@/lib/types";

const mockEntity: Entity = {
  id: "test-id-1",
  canonical_name: "Test Person",
  aliases: ["Test Alias", "Another Name"],
  type: "person",
  slug: "test-person",
  metadata: {
    nationality: "US",
    role_classifications: ["associate"],
    named_in_docs: true,
    accused: false,
    convicted: false,
  },
  derivation: "persons_registry",
  status: "published",
  created_at: "2024-01-01T00:00:00Z",
  updated_at: "2024-01-01T00:00:00Z",
};

describe("EntityCard", () => {
  it("renders entity name", () => {
    render(<EntityCard entity={mockEntity} />);
    expect(screen.getByText("Test Person")).toBeInTheDocument();
  });

  it("shows entity type badge", () => {
    render(<EntityCard entity={mockEntity} />);
    expect(screen.getByText("Person")).toBeInTheDocument();
  });

  it("shows aliases when not compact", () => {
    render(<EntityCard entity={mockEntity} />);
    expect(screen.getByText(/Test Alias, Another Name/)).toBeInTheDocument();
  });

  it("renders as a link with correct href", () => {
    render(<EntityCard entity={mockEntity} />);
    const link = screen.getByRole("link");
    expect(link).toHaveAttribute("href", "/person/test-person");
  });

  it("shows role classifications", () => {
    render(<EntityCard entity={mockEntity} />);
    expect(screen.getByText("associate")).toBeInTheDocument();
  });

  it("shows nationality", () => {
    render(<EntityCard entity={mockEntity} />);
    expect(screen.getByText("US")).toBeInTheDocument();
  });
});
