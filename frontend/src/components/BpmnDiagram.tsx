"use client";

import { useEffect, useRef, useState } from "react";

interface Props {
  /** BPMN element ids a document passed, in order: these are highlighted. */
  path?: string[];
  /** Number of documents per element, shown as small badges. */
  counts?: Record<string, number>;
  height?: number;
}

interface Connection {
  id: string;
  businessObject: { sourceRef?: { id: string }; targetRef?: { id: string } };
  waypoints?: unknown;
}

/** Renders frontend/public/bpmn/invoice-idp.bpmn with bpmn-js (read-only viewer with zoom and pan). */
export default function BpmnDiagram({ path = [], counts, height = 380 }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let destroyed = false;
    let viewer: { destroy: () => void } | null = null;

    (async () => {
      // bpmn-js touches the DOM on import, so load it only in the browser.
      const { default: NavigatedViewer } = await import("bpmn-js/lib/NavigatedViewer");
      const xml = await fetch("/bpmn/invoice-idp.bpmn").then((r) => r.text());
      if (destroyed || !container.current) return;
      const instance = new NavigatedViewer({ container: container.current });
      viewer = instance;
      try {
        await instance.importXML(xml);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Could not load the diagram");
        return;
      }
      const canvas = instance.get<{ zoom: (level: string) => void; addMarker: (id: string, cls: string) => void }>(
        "canvas",
      );
      canvas.zoom("fit-viewport");

      const passed = new Set(path);
      path.forEach((id) => canvas.addMarker(id, "idp-passed"));
      if (path.length) canvas.addMarker(path[path.length - 1], "idp-current");
      const registry = instance.get<{ filter: (fn: (e: Connection) => boolean) => Connection[] }>("elementRegistry");
      for (const flow of registry.filter((e) => Boolean(e.waypoints))) {
        const from = flow.businessObject.sourceRef?.id;
        const to = flow.businessObject.targetRef?.id;
        const index = from ? path.indexOf(from) : -1;
        if (from && to && passed.has(from) && path[index + 1] === to) canvas.addMarker(flow.id, "idp-passed");
      }

      if (counts) {
        const overlays = instance.get<{ add: (id: string, o: object) => void }>("overlays");
        for (const [id, count] of Object.entries(counts)) {
          try {
            overlays.add(id, {
              position: { top: -10, right: 10 },
              html: `<div class="idp-count" title="${count} documents">${count}</div>`,
            });
          } catch {
            // an id that is not in the diagram: ignore
          }
        }
      }
    })();

    return () => {
      destroyed = true;
      viewer?.destroy();
    };
  }, [path, counts]);

  return (
    <div>
      <div ref={container} style={{ height }} className="idp-bpmn w-full" data-testid="bpmn-diagram" />
      {error && <p className="text-sm text-rose-600">{error}</p>}
    </div>
  );
}
