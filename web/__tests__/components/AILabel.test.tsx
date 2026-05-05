import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import AILabel from "@/components/AILabel";

describe("AILabel", () => {
  it("renders AI-GENERATED badge for generated type", () => {
    render(<AILabel type="generated" />);
    expect(screen.getByText("AI-GENERATED")).toBeInTheDocument();
  });

  it("renders HYPOTHESIS badge for hypothesis type", () => {
    render(<AILabel type="hypothesis" />);
    expect(screen.getByText("HYPOTHESIS")).toBeInTheDocument();
  });

  it("displays confidence percentage", () => {
    render(<AILabel type="generated" confidence={0.85} />);
    expect(screen.getByText("85% confidence")).toBeInTheDocument();
  });

  it("shows UNREVIEWED banner when not reviewed", () => {
    render(<AILabel type="generated" reviewed={false} />);
    expect(screen.getByText("UNREVIEWED AI OUTPUT")).toBeInTheDocument();
  });

  it("does not show UNREVIEWED banner when reviewed", () => {
    render(<AILabel type="generated" reviewed={true} />);
    expect(screen.queryByText("UNREVIEWED AI OUTPUT")).not.toBeInTheDocument();
  });

  it("shows evidence button when evidence provided", () => {
    render(
      <AILabel
        type="generated"
        evidence={[{ claim_id: "abc-123", quote: "Test quote" }]}
      />
    );
    expect(screen.getByText("See evidence")).toBeInTheDocument();
  });

  it("displays model name", () => {
    render(<AILabel type="generated" model="claude-opus-4-7" />);
    expect(screen.getByText("Model: claude-opus-4-7")).toBeInTheDocument();
  });
});
