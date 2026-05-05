import { describe, it, expect, beforeEach } from "vitest";
import { useArchiveStore } from "@/lib/store";
import type { EntityType } from "@/lib/types";

describe("ArchiveStore", () => {
  beforeEach(() => {
    useArchiveStore.setState({
      selectedEntities: [],
      filters: {
        types: [],
        dateRange: [null, null],
        edgeTypes: [],
        confidence: 0,
      },
      viewMode: "graph",
      hypothesisDraft: { entities: [], results: null },
    });
  });

  it("adds selected entities", () => {
    const store = useArchiveStore.getState();
    store.addSelectedEntity("entity-1");
    expect(useArchiveStore.getState().selectedEntities).toContain("entity-1");
  });

  it("prevents duplicate selected entities", () => {
    const store = useArchiveStore.getState();
    store.addSelectedEntity("entity-1");
    store.addSelectedEntity("entity-1");
    expect(useArchiveStore.getState().selectedEntities).toHaveLength(1);
  });

  it("removes selected entities", () => {
    const store = useArchiveStore.getState();
    store.addSelectedEntity("entity-1");
    store.removeSelectedEntity("entity-1");
    expect(useArchiveStore.getState().selectedEntities).toHaveLength(0);
  });

  it("clears all selected entities", () => {
    const store = useArchiveStore.getState();
    store.addSelectedEntity("entity-1");
    store.addSelectedEntity("entity-2");
    store.clearSelectedEntities();
    expect(useArchiveStore.getState().selectedEntities).toHaveLength(0);
  });

  it("sets filters", () => {
    const store = useArchiveStore.getState();
    store.setFilters({ confidence: 0.7 });
    expect(useArchiveStore.getState().filters.confidence).toBe(0.7);
  });

  it("resets filters", () => {
    const store = useArchiveStore.getState();
    store.setFilters({ confidence: 0.9, types: ["person" as EntityType] });
    store.resetFilters();
    expect(useArchiveStore.getState().filters.confidence).toBe(0);
    expect(useArchiveStore.getState().filters.types).toHaveLength(0);
  });

  it("toggles entity type filter", () => {
    const store = useArchiveStore.getState();
    store.toggleEntityTypeFilter("person");
    expect(useArchiveStore.getState().filters.types).toContain("person");
    store.toggleEntityTypeFilter("person");
    expect(useArchiveStore.getState().filters.types).not.toContain("person");
  });

  it("sets view mode", () => {
    const store = useArchiveStore.getState();
    store.setViewMode("timeline");
    expect(useArchiveStore.getState().viewMode).toBe("timeline");
  });

  it("sets hypothesis entities", () => {
    const store = useArchiveStore.getState();
    store.setHypothesisEntities(["e1", "e2"]);
    expect(useArchiveStore.getState().hypothesisDraft.entities).toEqual([
      "e1",
      "e2",
    ]);
  });

  it("sets hypothesis results", () => {
    const store = useArchiveStore.getState();
    const results = [
      {
        label: "Test hypothesis",
        plausibility: "medium" as const,
        evidence: [],
        counter_evidence: [],
        falsifiable_test: "Test this",
      },
    ];
    store.setHypothesisResults(results);
    expect(useArchiveStore.getState().hypothesisDraft.results).toEqual(results);
  });
});
