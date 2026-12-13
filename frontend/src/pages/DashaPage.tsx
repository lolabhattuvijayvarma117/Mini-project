import { useApp } from "../context/AppContext";

const DASHA_COLORS = [
  "var(--primary)",
  "var(--bar-career)",
  "var(--bar-energy)",
  "var(--bar-money)",
  "var(--outline-green)",
  "var(--bar-love)",
  "var(--border)",
  "color-mix(in srgb, var(--primary) 45%, var(--surface))",
  "color-mix(in srgb, var(--bar-energy) 55%, var(--surface))",
];

export function DashaPage() {
  const { t, birth, chartResp, setOnboardingOpen } = useApp();

  if (!birth || !chartResp) {
    return (
      <div className="card">
        <h1>{t.dasha.title}</h1>
        <p>{t.chat.setupFirst}</p>
        <button type="button" className="btn btn-primary" onClick={() => setOnboardingOpen(true)}>
          {t.chat.setupBtn}
        </button>
      </div>
    );
  }

  const { chart } = chartResp;
  const activeMaha = chart.dasha_timeline.find((d) => d.lord === chart.mahadasha);

  return (
    <div>
      <h1>{t.dasha.title}</h1>

      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-value">{chart.mahadasha || "-"}</div>
          <div className="kpi-label">{t.dasha.mahadasha}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-value">{chart.antardasha || "-"}</div>
          <div className="kpi-label">{t.dasha.antardasha}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-value">{t.dasha.cycleValue}</div>
          <div className="kpi-label">{t.dasha.cycle}</div>
        </div>
      </div>

      <h2>{t.dasha.fullCycle}</h2>
      <div className="dasha-bar" role="img" aria-label={t.dasha.fullCycle}>
        {chart.dasha_timeline.map((d, idx) => {
          const width = (d.years / 120) * 100;
          const isNow = d.lord === chart.mahadasha;
          const narrow = width < 8;
          return (
            <div
              key={`${d.lord}-${d.start}`}
              className={`dasha-seg ${isNow ? "now" : ""} ${narrow ? "narrow" : ""}`}
              style={{
                width: `${width.toFixed(2)}%`,
                backgroundColor: DASHA_COLORS[idx % DASHA_COLORS.length],
              }}
              title={`${d.lord} (${d.years.toFixed(1)}y)`}
            >
              <span>{width > 7 ? d.lord : d.lord.slice(0, 2)}</span>
            </div>
          );
        })}
      </div>

      {activeMaha && (
        <section style={{ marginTop: 20, marginBottom: 22 }}>
          <h2>{t.dasha.subPeriods}</h2>
          <div className="chip-row">
            {activeMaha.antardashas.map((sub) => {
              const isNow = sub.lord === chart.antardasha;
              return (
                <span key={`${sub.lord}-${sub.start}`} className={`pill ${isNow ? "pill-solid" : ""}`}>
                  {sub.lord} · {sub.years.toFixed(2)} y
                </span>
              );
            })}
          </div>
        </section>
      )}

      <h2>{t.dasha.schedule}</h2>
      <div className="table-wrapper" role="region" aria-label={t.dasha.schedule} tabIndex={0}>
        <table className="data-table">
          <thead>
            <tr>
              <th>Mahadasha</th>
              <th>{t.dasha.years}</th>
              <th>{t.dasha.start}</th>
              <th>{t.dasha.end}</th>
            </tr>
          </thead>
          <tbody>
            {chart.dasha_timeline.map((d) => (
              <tr key={`${d.lord}-${d.start}`}>
                <th>{d.lord}</th>
                <td>{d.years.toFixed(2)}</td>
                <td>{d.start}</td>
                <td>{d.end}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
