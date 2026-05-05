import { describe, it, expect } from "vitest";
import {
  slugify,
  formatDate,
  formatShortDate,
  confidenceLabel,
  confidenceColor,
  derivationLabel,
  entityTypeName,
  entityTypePath,
  truncateText,
  formatNumber,
  cn,
} from "@/lib/utils";

describe("utils", () => {
  describe("slugify", () => {
    it("converts to lowercase with hyphens", () => {
      expect(slugify("John Doe")).toBe("john-doe");
    });

    it("removes special characters", () => {
      expect(slugify("Jean-Paul Sartre")).toBe("jean-paul-sartre");
    });
  });

  describe("formatDate", () => {
    it("formats date string", () => {
      const result = formatDate("2024-03-15");
      expect(result).toContain("2024");
      expect(result).toContain("March");
    });

    it("returns Unknown date for null", () => {
      expect(formatDate(null)).toBe("Unknown date");
    });
  });

  describe("confidenceLabel", () => {
    it("returns High for >= 0.9", () => {
      expect(confidenceLabel(0.95)).toBe("High");
    });
    it("returns Medium for >= 0.6", () => {
      expect(confidenceLabel(0.7)).toBe("Medium");
    });
    it("returns Low for < 0.6", () => {
      expect(confidenceLabel(0.3)).toBe("Low");
    });
  });

  describe("derivationLabel", () => {
    it("maps known derivations", () => {
      expect(derivationLabel("direct_quote")).toBe("Direct Quote");
      expect(derivationLabel("co_occurrence_inferred")).toBe("Co-occurrence Inferred");
      expect(derivationLabel("gnn_predicted")).toBe("GNN Predicted");
      expect(derivationLabel("ai_hypothesis")).toBe("AI Hypothesis");
    });

    it("returns raw string for unknown", () => {
      expect(derivationLabel("custom_type")).toBe("custom_type");
    });
  });

  describe("entityTypeName", () => {
    it("maps known types", () => {
      expect(entityTypeName("person")).toBe("Person");
      expect(entityTypeName("organization")).toBe("Organization");
      expect(entityTypeName("place")).toBe("Place");
    });

    it("returns raw string for unknown", () => {
      expect(entityTypeName("unknown_type")).toBe("unknown_type");
    });
  });

  describe("entityTypePath", () => {
    it("maps person to /person", () => {
      expect(entityTypePath("person")).toBe("/person");
    });
    it("maps organization to /org", () => {
      expect(entityTypePath("organization")).toBe("/org");
    });
    it("maps place to /place", () => {
      expect(entityTypePath("place")).toBe("/place");
    });
  });

  describe("truncateText", () => {
    it("returns text as-is if under max length", () => {
      expect(truncateText("hello", 10)).toBe("hello");
    });
    it("truncates and adds ellipsis", () => {
      expect(truncateText("hello world this is long", 10)).toBe("hello w...");
    });
  });

  describe("formatNumber", () => {
    it("formats large numbers with commas", () => {
      expect(formatNumber(1234567)).toBe("1,234,567");
    });
  });

  describe("cn", () => {
    it("merges class names", () => {
      expect(cn("foo", "bar")).toContain("foo");
      expect(cn("foo", "bar")).toContain("bar");
    });
  });
});
