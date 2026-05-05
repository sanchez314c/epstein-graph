import { create } from "zustand";
import type { Filters, Hypothesis, EntityType } from "./types";

interface ArchiveStore {
  selectedEntities: string[];
  filters: Filters;
  viewMode: "graph" | "timeline" | "map" | "search";
  hypothesisDraft: {
    entities: string[];
    results: Hypothesis[] | null;
  };

  // Actions
  setSelectedEntities: (entities: string[]) => void;
  addSelectedEntity: (id: string) => void;
  removeSelectedEntity: (id: string) => void;
  clearSelectedEntities: () => void;
  setFilters: (filters: Partial<Filters>) => void;
  resetFilters: () => void;
  setViewMode: (mode: "graph" | "timeline" | "map" | "search") => void;
  setHypothesisEntities: (entities: string[]) => void;
  setHypothesisResults: (results: Hypothesis[] | null) => void;
  toggleEntityTypeFilter: (type: EntityType) => void;
}

const defaultFilters: Filters = {
  types: [],
  dateRange: [null, null],
  edgeTypes: [],
  confidence: 0,
};

export const useArchiveStore = create<ArchiveStore>((set) => ({
  selectedEntities: [],
  filters: { ...defaultFilters },
  viewMode: "graph",
  hypothesisDraft: { entities: [], results: null },

  setSelectedEntities: (entities) =>
    set({ selectedEntities: entities }),

  addSelectedEntity: (id) =>
    set((state) => ({
      selectedEntities: state.selectedEntities.includes(id)
        ? state.selectedEntities
        : [...state.selectedEntities, id],
    })),

  removeSelectedEntity: (id) =>
    set((state) => ({
      selectedEntities: state.selectedEntities.filter((e) => e !== id),
    })),

  clearSelectedEntities: () => set({ selectedEntities: [] }),

  setFilters: (partial) =>
    set((state) => ({
      filters: { ...state.filters, ...partial },
    })),

  resetFilters: () => set({ filters: { ...defaultFilters } }),

  setViewMode: (mode) => set({ viewMode: mode }),

  setHypothesisEntities: (entities) =>
    set((state) => ({
      hypothesisDraft: { ...state.hypothesisDraft, entities },
    })),

  setHypothesisResults: (results) =>
    set((state) => ({
      hypothesisDraft: { ...state.hypothesisDraft, results },
    })),

  toggleEntityTypeFilter: (type) =>
    set((state) => ({
      filters: {
        ...state.filters,
        types: state.filters.types.includes(type)
          ? state.filters.types.filter((t) => t !== type)
          : [...state.filters.types, type],
      },
    })),
}));
