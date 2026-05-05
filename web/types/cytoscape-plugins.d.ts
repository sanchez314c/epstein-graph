declare module "cytoscape-cola" {
  import cytoscape from "cytoscape";
  const plugin: cytoscape.Ext;
  export default plugin;
}

declare module "cytoscape-popper" {
  import cytoscape from "cytoscape";
  const plugin: cytoscape.Ext;
  export default plugin;
}

declare module "vis-timeline" {
  export class Timeline {
    constructor(
      container: HTMLElement,
      items: DataSet<unknown>,
      options?: Record<string, unknown>
    );
    on(event: string, callback: (properties: Record<string, unknown>) => void): void;
    destroy(): void;
    fit(): void;
  }
}

declare module "vis-data" {
  export class DataSet<T> {
    constructor(data: T[]);
    add(data: T | T[]): void;
    remove(id: string | number): void;
    clear(): void;
  }
}

declare module "leaflet.markercluster" {
  import * as L from "leaflet";
  export class MarkerClusterGroup extends L.LayerGroup {
    constructor(options?: Record<string, unknown>);
    addLayer(layer: L.Layer): this;
    clearLayers(): this;
  }
  export default MarkerClusterGroup;
}
