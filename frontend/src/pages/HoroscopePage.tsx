import { useEffect, useState } from "react";
import { api, HoroscopeResponse } from "../api/client";
import { RaashiGlyph } from "../components/ChartsSvg";
import { useApp } from "../context/AppContext";

export function HoroscopePage() {
  const { lang, t, birth, chartResp } = useApp();
  const userMoonSign = chartResp?.chart.moon_sign || "Aries";
  const [selectedSign, setSelectedSign] = useState<string>(userMoonSign);
  const [day, setDay] = useState<"today" | "tomorrow">("today");
  const [data, setData] = useState<HoroscopeResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (chartResp?.chart.moon_sign) {
      setSelectedSign(chartResp.chart.moon_sign);
    }
  }, [chartResp?.chart.moon_sign]);

  useEffect(() => {
    setError(null);
    api.getHoroscope(selectedSign, day, birth || "Delhi", lang)
      .then(setData)
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load horoscope."));
  }, [selectedSign, day, birth, lang]);

  const active = data?.selected;

  return (
    <div>
      <h1>{t.horoscope.title}</h1>
      <p className="muted">{t.horoscope.subtitle}</p>

      <div style={{ display: "flex", gap: 10, marginBottom: 18 }} role="tablist" aria-label="Horoscope day">
        {(["today", "tomorrow"] as const).map((d) => (
          <button
            key={d}
            type="button"
            role="tab"
            aria-selected={day === d}
            className={`btn ${day === d ? "btn-primary" : ""}`}
            onClick={() => setDay(d)}
          >
            {d === "today" ? t.horoscope.today : t.horoscope.tomorrow}
          </button>
        ))}
      </div>

      {error && <div className="alert alert-danger">{error}</div>}

      {data && (
        <>
          <div className="grid-4" style={{ marginBottom: 22 }}>
            {data.signs.map((s) => {
              const isSelected = s.sign === selectedSign;
              const isUserSign = chartResp?.chart.moon_sign === s.sign;
              return (
                <button
                  key={s.sign}
                  type="button"
                  className={`card card-hover ${isSelected ? "card-selected" : ""}`}
                  onClick={() => setSelectedSign(s.sign)}
                  aria-pressed={isSelected}
                  style={{
                    textAlign: "left",
                    cursor: "pointer",
                  }}
                >
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
                    <span style={{ color: "var(--text)" }}>
                      <RaashiGlyph sign={s.sign} size={30} />
                    </span>
                    <span className="pill">{s.rule_id}</span>
                  </div>
                  <div style={{ fontWeight: 700, fontSize: "1.02rem", color: "var(--text)" }}>
                    {s.sign_label || s.sign}
                  </div>
                  <div style={{ fontSize: "0.86rem", color: isSelected ? "var(--text)" : "var(--text-muted)" }}>
                    {s.sanskrit}
                  </div>
                  {isUserSign && (
                    <div style={{ marginTop: 8 }}>
                      <span className="pill">{t.horoscope.yourSignBadge}</span>
                    </div>
                  )}
                </button>
              );
            })}
          </div>

          {active && (
            <section className="card" aria-live="polite">
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 10 }}>
                <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <RaashiGlyph sign={active.sign} size={40} />
                  <div>
                    <h2 style={{ margin: 0 }}>
                      {active.sign_label || active.sign} ({active.sanskrit})
                    </h2>
                    <div className="muted" style={{ fontSize: "0.9rem" }}>
                      {data.date} · {t.horoscope.transitNote}: {data.transit_moon_sign_label || data.transit_moon_sign}
                    </div>
                  </div>
                </div>
                <span className="pill pill-solid">{active.rule_id}</span>
              </div>

              <p style={{ fontSize: "1.04rem", lineHeight: 1.65 }}>{active.outlook}</p>

              <div className="kpi-grid" style={{ marginTop: 14 }}>
                <div className="kpi-card">
                  <div className="kpi-value" style={{ fontSize: "1.1rem" }}>{active.mood}</div>
                  <div className="kpi-label">{t.horoscope.mood}</div>
                </div>
                <div className="kpi-card">
                  <div className="kpi-value">{active.lucky_number}</div>
                  <div className="kpi-label">{t.horoscope.luckyNumber}</div>
                </div>
                <div className="kpi-card">
                  <div style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
                    <span
                      aria-hidden="true"
                      style={{
                        width: 18,
                        height: 18,
                        borderRadius: "50%",
                        backgroundColor: active.lucky_colour_hex,
                        border: "1px solid var(--border)",
                        display: "inline-block",
                      }}
                    />
                    <span className="kpi-value" style={{ fontSize: "1.05rem" }}>{active.lucky_colour}</span>
                  </div>
                  <div className="kpi-label">{t.horoscope.luckyColour}</div>
                </div>
              </div>

              <div className="grid-2" style={{ marginTop: 12 }}>
                {(["love", "career", "money", "energy"] as const).map((k) => {
                  const barColors = {
                    love: "var(--bar-love)",
                    career: "var(--bar-career)",
                    money: "var(--bar-money)",
                    energy: "var(--bar-energy)",
                  };
                  return (
                    <div key={k}>
                      <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 6, fontSize: "0.9rem" }}>
                        <span>{t.horoscope.bars[k]}</span>
                        <span style={{ color: "var(--text)", fontWeight: 700 }}>{active.bars[k]}%</span>
                      </div>
                      <div className="score-bar-track">
                        <div
                          className="score-bar-fill"
                          style={{ width: `${active.bars[k]}%`, backgroundColor: barColors[k] }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
