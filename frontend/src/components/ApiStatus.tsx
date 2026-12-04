"use client";

import { useEffect, useState } from "react";
import { API_URL } from "@/lib/api";

/** Pings /health so a visitor sees whether the free-tier API and database are awake. */
export default function ApiStatus() {
  const [online, setOnline] = useState<boolean | null>(null);

  useEffect(() => {
    let stopped = false;
    const check = async () => {
      try {
        const response = await fetch(`${API_URL}/health`, { cache: "no-store" });
        if (!stopped) setOnline(response.ok);
        if (response.ok) return;
      } catch {
        if (!stopped) setOnline(false);
      }
      if (!stopped) setTimeout(check, 3000);
    };
    check();
    return () => {
      stopped = true;
    };
  }, []);

  const [color, text] =
    online === null
      ? ["bg-slate-300", "Checking API…"]
      : online
        ? ["bg-emerald-500", "API online"]
        : ["bg-amber-400 animate-pulse", "Waking up the API…"];
  return (
    <div className="inline-flex items-center gap-2 text-xs text-slate-500" data-testid="api-status">
      <span className={`h-2 w-2 rounded-full ${color}`} />
      {text}
    </div>
  );
}
