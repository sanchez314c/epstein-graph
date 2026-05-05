// Epstein Graph — browser UI
// Loads nodes.json + edges.json, renders cytoscape graph, provides search/drill-down.

function esc(s) {
  const d = document.createElement("div");
  d.textContent = s;
  return d.innerHTML;
}

const TYPE_COLOR = {
  person: "#36c1b8",
  organization: "#ff8e26",
  shell_company: "#9266ff",
  location: "#71a5ff",
  aircraft: "#ffc93d",
  other: "#8a92a6",
};

const STYLESHEET = [
  {
    selector: "node",
    style: {
      "background-color": ele => TYPE_COLOR[ele.data("t")] || "#8a92a6",
      label: "data(n)",
      color: "#e6e9ef",
      "font-family": "JetBrains Mono, monospace",
      "font-size": ele => 10 + Math.min(18, Math.log2((ele.data("mc") || 1) + 1) * 1.5),
      "text-outline-color": "#0a0c10",
      "text-outline-width": 3,
      "text-margin-y": -8,
      "text-wrap": "wrap",
      "text-max-width": 140,
      "text-halign": "center",
      "text-valign": "bottom",
      width: ele => 18 + Math.min(70, Math.log2((ele.data("mc") || 1) + 1) * 6),
      height: ele => 18 + Math.min(70, Math.log2((ele.data("mc") || 1) + 1) * 6),
      "border-width": 1.5,
      "border-color": "#252a35",
    },
  },
  {
    selector: "node:selected",
    style: {
      "border-width": 3,
      "border-color": "#ff8e26",
    },
  },
  {
    selector: "edge",
    style: {
      "line-color": ele => {
        const rel = ele.data("r") || "";
        if (rel === "victim_of") return "#d34848";
        if (rel === "traveled_with") return "#71a5ff";
        if (rel === "associated_with") return "#9266ff";
        if (rel === "communicated_with") return "#ffc93d";
        if (rel === "owned_by") return "#36c1b8";
        return "#3a4156";
      },
      width: ele => Math.min(6, Math.max(1, Math.log2((ele.data("w") || 1) + 1))),
      "curve-style": "bezier",
      "target-arrow-shape": "triangle",
      "target-arrow-color": "#3a4156",
      opacity: 0.7,
    },
  },
  {
    selector: "edge:selected",
    style: {
      "line-color": "#ff8e26",
      "target-arrow-color": "#ff8e26",
      opacity: 1,
      width: 4,
    },
  },
];

let cy, allNodes, allEdges, fuse, state = {
  minMentions: 5,
  maxNodes: 200,
  types: new Set(["person", "organization", "shell_company", "location", "aircraft"]),
  edgeTypes: new Set([
    "traveled_with", "associated_with", "communicated_with",
    "owned_by", "victim_of", "employed_by", "represented_by", "paid_by",
  ]),
};

async function loadData() {
  const [nodes, edges] = await Promise.all([
    fetch("data/nodes.json").then(r => r.json()),
    fetch("data/edges.json").then(r => r.json()),
  ]);
  return { nodes, edges };
}

function buildFuseIndex(nodes) {
  return new Fuse(nodes, {
    keys: ["n", "a"],
    threshold: 0.3,
    includeScore: true,
    minMatchCharLength: 2,
  });
}

function filterNodes() {
  let filtered = allNodes.filter(n => state.types.has(n.t));
  filtered = filtered.filter(n => (n.mc || 0) + (n.nc || 0) >= state.minMentions);
  filtered.sort((a, b) => ((b.mc || 0) + (b.nc || 0)) - ((a.mc || 0) + (a.nc || 0)));
  return filtered.slice(0, state.maxNodes);
}

function filterEdges(visibleNodeIds) {
  return allEdges.filter(e =>
    visibleNodeIds.has(e.s) && visibleNodeIds.has(e.t) &&
    state.edgeTypes.has(e.r)
  );
}

function render() {
  const nodes = filterNodes();
  const ids = new Set(nodes.map(n => n.id));
  const edges = filterEdges(ids);

  document.getElementById("stats").innerHTML =
    `<span>Entities: <b>${nodes.length}</b> / ${allNodes.length}</span>` +
    `<span>Relations: <b>${edges.length}</b> / ${allEdges.length}</span>`;

  cy.elements().remove();
  cy.add([
    ...nodes.map(n => ({ group: "nodes", data: n })),
    ...edges.map(e => ({
      group: "edges",
      data: {
        ...e,
        id: `${e.s}:${e.t}:${e.r}`,
        source: e.s,
        target: e.t,
      },
    })),
  ]);

  const layout = cy.layout({
    name: "fcose",
    animate: false,
    fit: true,
    padding: 40,
    nodeSeparation: 75,
    idealEdgeLength: ele => 120 + 80 / Math.max(1, (ele.data("w") || 1)),
    edgeElasticity: ele => 0.45 * Math.log2((ele.data("w") || 1) + 1),
    gravity: 0.4,
    gravityRange: 3.8,
    numIter: 2500,
    randomize: true,
    quality: "proof",
    nodeRepulsion: 6500,
  });
  layout.run();
}

function showNodeDetails(node) {
  const d = node.data();
  const tags = (d.tg || []).map(t => `<span class="tag on">${esc(t)}</span>`).join("");
  const aliases = (d.a || []).slice(0, 8).map(esc).join(", ") || "—";
  const mentionTotal = (d.mc || 0) + (d.nc || 0);

  // find incident edges
  const incident = cy.edges().filter(e => e.data("s") === d.id || e.data("t") === d.id);
  const edgeHtml = incident.map(e => {
    const ed = e.data();
    const otherId = ed.s === d.id ? ed.t : ed.s;
    const other = cy.getElementById(otherId).data();
    const direction = ed.s === d.id ? "→" : "←";
    return `<div class="edge">
      <div><span class="rel">${esc(ed.r)}</span> ${direction} <span class="other">${esc(other?.n || otherId)}</span></div>
      <div class="meta">weight=${ed.w || 0} · confidence=${(ed.c || 0).toFixed(2)} · ${esc(ed.df || "?")} → ${esc(ed.dl || "?")}</div>
    </div>`;
  }).slice(0, 50).join("");

  document.getElementById("details").innerHTML = `
    <h3>${esc(d.n)}</h3>
    <div class="kv">
      <div class="k">type</div><div class="v">${esc(d.t)}</div>
      <div class="k">mentions</div><div class="v">${mentionTotal} <small>(rh:${d.mc || 0} + our-ner:${d.nc || 0})</small></div>
      <div class="k">derivation</div><div class="v">${esc(d.d || "—")}</div>
      <div class="k">aliases</div><div class="v">${aliases}</div>
      <div class="k">tags</div><div class="v">${tags || "—"}</div>
    </div>
    <h4 style="color:#36c1b8; margin:12px 0 4px">Relationships (${incident.length})</h4>
    ${edgeHtml || "<p style='color:#8a92a6; font-size:11px'>No incident edges at current filter.</p>"}
    <p style="color:#8a92a6; font-size:10px; margin-top:16px">id: ${d.id}</p>
  `;
}

function showEdgeDetails(edge) {
  const d = edge.data();
  const source = cy.getElementById(d.s).data();
  const target = cy.getElementById(d.t).data();

  document.getElementById("details").innerHTML = `
    <h3>${esc(d.r)}</h3>
    <div class="kv">
      <div class="k">source</div><div class="v">${esc(source?.n || d.s)}</div>
      <div class="k">target</div><div class="v">${esc(target?.n || d.t)}</div>
      <div class="k">weight</div><div class="v">${d.w || 0}</div>
      <div class="k">confidence</div><div class="v">${(d.c || 0).toFixed(2)}</div>
      <div class="k">date range</div><div class="v">${esc(d.df || "?")} → ${esc(d.dl || "?")}</div>
    </div>
    <p style="color:#8a92a6; font-size:10px; margin-top:12px">
      Evidence citation details live in the source graph (EFTA doc IDs).
      Browser bundle shows only summary — full evidence via the forthcoming document viewer.
    </p>
  `;
}

function handleSearch() {
  const q = document.getElementById("search").value.trim();
  const out = document.getElementById("search-results");
  if (q.length < 2) { out.innerHTML = ""; return; }
  const hits = fuse.search(q).slice(0, 12);
  out.innerHTML = hits.map(h => {
    const n = h.item;
    return `<div class="hit" data-id="${esc(n.id)}">
      <b>${esc(n.n)}</b>
      <span class="meta">${esc(n.t)} · ${(n.mc || 0) + (n.nc || 0)}</span>
    </div>`;
  }).join("");
  out.querySelectorAll(".hit").forEach(el => {
    el.onclick = () => {
      const id = el.dataset.id;
      const ele = cy.getElementById(id);
      if (ele.length) {
        cy.center(ele);
        cy.zoom(1.5);
        ele.select();
        showNodeDetails(ele);
      } else {
        // Not in current filter — bump filter temporarily
        const node = allNodes.find(n => n.id === id);
        if (node) {
          state.maxNodes = Math.max(state.maxNodes, 1000);
          state.minMentions = 0;
          document.getElementById("max-nodes").value = state.maxNodes;
          document.getElementById("min-mentions").value = 0;
          document.getElementById("max-nodes-val").textContent = state.maxNodes;
          document.getElementById("min-mentions-val").textContent = 0;
          render();
          const e = cy.getElementById(id);
          if (e.length) {
            cy.center(e);
            cy.zoom(1.5);
            e.select();
            showNodeDetails(e);
          }
        }
      }
    };
  });
}

function wireControls() {
  document.querySelectorAll(".type-filter").forEach(el => {
    el.onchange = () => {
      if (el.checked) state.types.add(el.value);
      else state.types.delete(el.value);
      render();
    };
  });
  document.querySelectorAll(".edge-filter").forEach(el => {
    el.onchange = () => {
      if (el.checked) state.edgeTypes.add(el.value);
      else state.edgeTypes.delete(el.value);
      render();
    };
  });
  document.getElementById("min-mentions").oninput = e => {
    state.minMentions = parseInt(e.target.value);
    document.getElementById("min-mentions-val").textContent = state.minMentions;
    render();
  };
  document.getElementById("max-nodes").oninput = e => {
    state.maxNodes = parseInt(e.target.value);
    document.getElementById("max-nodes-val").textContent = state.maxNodes;
    render();
  };
  document.getElementById("search").oninput = handleSearch;
  document.getElementById("reset-view").onclick = () => {
    cy.fit(undefined, 40);
  };
}

async function main() {
  // Register fcose layout extension (cytoscape pattern: use(ext) before first use)
  if (typeof cytoscapeFcose !== "undefined") {
    cytoscape.use(cytoscapeFcose);
  } else if (typeof window.cytoscapeFcose !== "undefined") {
    cytoscape.use(window.cytoscapeFcose);
  }

  const { nodes, edges } = await loadData();

  // Filter out FOIA redaction markers — they should not render as entities
  const isRedactionName = n => /^\(b\)\s*\(\d+\)/.test(n.n || "") || !n.n || /^\s*$/.test(n.n);
  allNodes = nodes.filter(n => !isRedactionName(n));
  const validIds = new Set(allNodes.map(n => n.id));
  allEdges = edges.filter(e => validIds.has(e.s) && validIds.has(e.t));

  fuse = buildFuseIndex(allNodes);
  document.getElementById("generated-at").textContent =
    `Dataset: ${allNodes.length} entities, ${allEdges.length} relationships (redactions filtered). Built ${new Date().toISOString()}`;

  cy = cytoscape({
    container: document.getElementById("cy"),
    style: STYLESHEET,
    wheelSensitivity: 0.2,
    layout: { name: "preset" },
  });

  cy.on("tap", "node", evt => showNodeDetails(evt.target));
  cy.on("tap", "edge", evt => showEdgeDetails(evt.target));
  cy.on("tap", evt => {
    if (evt.target === cy) {
      document.getElementById("details").innerHTML =
        '<p class="placeholder">Click a node or edge to see details and citations.</p>';
    }
  });

  wireControls();
  render();
}

main();
