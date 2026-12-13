import { useState } from "react";
import { ChatSource, MatchedRule } from "../api/client";
import { useApp } from "../context/AppContext";

interface RuleChipsProps {
  ruleIds: string[];
  rules?: MatchedRule[];
}

export function RuleChips({ ruleIds, rules = [] }: RuleChipsProps) {
  const { t } = useApp();
  const [expandedId, setExpandedId] = useState<string | null>(null);

  if (!ruleIds.length) return null;

  const byId = new Map(rules.map((r) => [r.rule_id, r]));
  const expandedRule = expandedId ? byId.get(expandedId) : undefined;

  return (
    <div>
      <div className="chip-row" style={{ marginTop: 6 }}>
        {ruleIds.map((rid, idx) => {
          const detail = byId.get(rid);
          if (!detail) {
            return (
              <span key={`${rid}-${idx}`} className="pill">
                {rid}
              </span>
            );
          }
          const isOpen = expandedId === rid;
          return (
            <button
              key={`${rid}-${idx}`}
              type="button"
              className={`pill ${isOpen ? "pill-solid" : ""}`}
              style={{ cursor: "pointer" }}
              aria-expanded={isOpen}
              aria-label={`${rid} ${t.chat.expandRuleHint}`}
              onClick={() => setExpandedId(isOpen ? null : rid)}
            >
              {rid} {isOpen ? "▴" : "▾"}
            </button>
          );
        })}
      </div>

      {expandedRule && (
        <div
          className="sentence-card"
          style={{ marginTop: 8, marginBottom: 0, background: "var(--surface)" }}
          role="region"
          aria-label={expandedRule.rule_id}
        >
          <div style={{ fontSize: "0.9rem", marginBottom: 4 }}>{expandedRule.interpretation}</div>
          {expandedRule.condition && (
            <div className="muted" style={{ fontSize: "0.82rem" }}>
              {t.chat.condition}: <code>{expandedRule.condition}</code>
            </div>
          )}
          {(expandedRule.source_title || expandedRule.source_locator) && (
            <div className="muted" style={{ fontSize: "0.82rem", marginTop: 2 }}>
              {t.chat.source}:{" "}
              {[expandedRule.source_title, expandedRule.source_locator].filter(Boolean).join(" — ")}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export function RulesUsedPanel({ rules }: { rules: MatchedRule[] }) {
  const { t } = useApp();
  const [open, setOpen] = useState(false);

  if (!rules.length) return null;

  return (
    <div style={{ marginTop: 10 }}>
      <button
        type="button"
        className="btn"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        style={{ minHeight: 38, padding: "6px 12px", fontSize: "0.85rem" }}
      >
        {t.chat.rulesUsed} ({rules.length}) {open ? "▴" : "▾"}
      </button>
      {open && (
        <div style={{ marginTop: 10, display: "grid", gap: 8 }}>
          {rules.map((r) => (
            <div key={r.rule_id} className="sentence-card" style={{ marginBottom: 0 }}>
              <div style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 4 }}>
                <span className="pill pill-solid">{r.rule_id}</span>
                <span className="muted" style={{ fontSize: "0.84rem", textTransform: "capitalize" }}>
                  {r.topic}
                </span>
              </div>
              <div style={{ fontSize: "0.92rem", marginBottom: 4 }}>{r.interpretation}</div>
              {r.condition && (
                <div className="muted" style={{ fontSize: "0.82rem" }}>
                  {t.chat.condition}: <code>{r.condition}</code>
                </div>
              )}
              {(r.source_title || r.source_locator) && (
                <div className="muted" style={{ fontSize: "0.8rem", marginTop: 2 }}>
                  {t.chat.source}: {[r.source_title, r.source_locator].filter(Boolean).join(" — ")}
                </div>
              )}
              {!r.source_title && r.reference && (
                <div className="muted" style={{ fontSize: "0.8rem", marginTop: 2 }}>
                  {r.reference}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function SourcesSection({ sources }: { sources?: ChatSource[] }) {
  const { t } = useApp();
  if (!sources || sources.length === 0) return null;

  return (
    <section
      style={{
        marginTop: 12,
        paddingTop: 10,
        borderTop: "1px solid var(--border)",
      }}
      aria-label={t.chat.sourcesTitle}
    >
      <div style={{ fontSize: "0.85rem", fontWeight: 700, marginBottom: 6 }}>
        {t.chat.sourcesTitle}
      </div>
      <ul style={{ margin: 0, paddingLeft: 18, fontSize: "0.84rem" }}>
        {sources.map((src) => (
          <li key={src.id} style={{ marginBottom: 4 }}>
            <span className="pill" style={{ marginRight: 6 }}>
              {src.id}
            </span>
            <strong>{src.source_title}</strong>
            {src.source_author ? ` — ${src.source_author}` : ""}
            {src.source_locator ? ` (${src.source_locator})` : ""}
            {src.source_url && /^https?:\/\//i.test(src.source_url) ? (
              <>
                {" "}
                <a href={src.source_url} target="_blank" rel="noopener noreferrer">
                  {t.chat.source}
                </a>
              </>
            ) : null}
          </li>
        ))}
      </ul>
    </section>
  );
}
