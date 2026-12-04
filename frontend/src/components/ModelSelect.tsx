"use client";

import { useModels } from "@/lib/hooks";
import { Select } from "./ui";

/** Model picker that says what each choice will actually do in this deployment. */
export default function ModelSelect({
  value,
  onChange,
  allowDefault = false,
  onlyRecorded = false,
}: {
  value: string;
  onChange: (model: string) => void;
  allowDefault?: boolean;
  onlyRecorded?: boolean;
}) {
  const { data: models = [] } = useModels();
  const shown = onlyRecorded ? models.filter((m) => m.provider === "rules" || m.recorded_prompts.length) : models;
  return (
    <Select value={value} onChange={(e) => onChange(e.target.value)} aria-label="Extraction model">
      {allowDefault && <option value="">Template default</option>}
      {shown.map((m) => {
        const how =
          m.provider === "rules"
            ? "no LLM"
            : m.live
              ? "live API"
              : m.recorded_prompts.length
                ? "recorded responses"
                : "needs an API key";
        return (
          <option key={m.id} value={m.id}>
            {m.label} ({how})
          </option>
        );
      })}
    </Select>
  );
}
