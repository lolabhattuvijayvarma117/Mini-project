import { useState } from "react";
import { ChatBasisChip } from "../api/client";
import { useApp } from "../context/AppContext";

interface ChartBasisChipsProps {
  chips?: ChatBasisChip[];
}

export function ChartBasisChips({ chips = [] }: ChartBasisChipsProps) {
  const { t } = useApp();
  const [expandedId, setExpandedId] = useState<string | null>(null);

  if (!chips.length) return null;

  const byId = new Map(chips.map((c) => [c.id, c]));
  const expandedChip = expandedId ? byId.get(expandedId) : undefined;

  return (
    <div style={{ marginTop: 12 }}>
      <div className="muted" style={{ fontSize: "0.82rem", fontWeight: 600, marginBottom: 4 }}>
        {t.chat.basedOnChart}
      </div>
      <div className="chip-row" style={{ marginTop: 4 }}>
        {chips.map((chip) => {
          const isOpen = expandedId === chip.id;
          return (
            <button
              key={chip.id}
              type="button"
              className={`pill ${isOpen ? "pill-solid" : ""}`}
              style={{ cursor: "pointer" }}
              aria-expanded={isOpen}
              aria-label={`${chip.label} — ${t.chat.expandChipHint}`}
              onClick={() => setExpandedId(isOpen ? null : chip.id)}
            >
              {chip.label} {isOpen ? "▴" : "▾"}
            </button>
          );
        })}
      </div>

      {expandedChip && (
        <div
          className="sentence-card"
          style={{ marginTop: 8, marginBottom: 0, background: "var(--surface)" }}
          role="region"
          aria-label={expandedChip.label}
        >
          <div style={{ fontSize: "0.9rem" }}>{expandedChip.detail}</div>
        </div>
      )}
    </div>
  );
}
