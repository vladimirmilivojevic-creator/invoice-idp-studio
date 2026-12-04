"use client";

import { useEffect, useState } from "react";
import { apiObjectUrl } from "@/lib/api";

/** The PDF needs the auth header, so we fetch it as a blob and show it from a local object URL. */
export default function PdfPreview({ documentId, height = 720 }: { documentId: number; height?: number }) {
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let objectUrl: string | null = null;
    apiObjectUrl(`/api/documents/${documentId}/file`)
      .then((created) => {
        objectUrl = created;
        setUrl(created);
      })
      .catch((err: Error) => setError(err.message));
    return () => {
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [documentId]);

  if (error) return <p className="text-sm text-rose-600">{error}</p>;
  if (!url) return <div style={{ height }} className="animate-pulse rounded-lg bg-slate-100" />;
  return (
    <iframe
      src={`${url}#toolbar=0&navpanes=0&view=FitH`}
      title="Document preview"
      style={{ height }}
      className="w-full rounded-lg border border-slate-200 bg-slate-100"
    />
  );
}
