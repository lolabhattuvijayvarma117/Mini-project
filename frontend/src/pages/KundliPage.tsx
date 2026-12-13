import { useState } from "react";
import { api } from "../api/client";
import { NorthIndianSvg, ZodiacWheelSvg } from "../components/ChartsSvg";
import { useApp } from "../context/AppContext";

export function KundliPage() {
  const { t, birth, chartResp, setOnboardingOpen } = useApp();
  const [style, setStyle] = useState<"wheel" | "north">("wheel");
  const [downloading, setDownloading] = useState(false);

  if (!birth || !chartResp) {
    return (
      <div className="card">
        <h1>{t.kundli.title}</h1>
        <p>{t.chat.setupFirst}</p>
        <button type="button" className="btn btn-primary" onClick={() => setOnboardingOpen(true)}>
          {t.chat.setupBtn}
        </button>
      </div>
    );
  }

  const { chart, doshas } = chartResp;
  const moon = chart.planets.find((p) => p.planet === "Moon");

  const handleDownloadPdf = async () => {
    setDownloading(true);
    try {
      const blob = await api.downloadChartPdf(birth);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `jyotishgpt_kundli_${chart.name.replace(/[^a-zA-Z0-9_-]/g, "_")}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12, marginBottom: 14 }}>
        <h1 style={{ margin: 0 }}>{t.kundli.title}</h1>
        <button type="button" className="btn btn-primary" onClick={() => void handleDownloadPdf()} disabled={downloading}>
          {t.kundli.downloadPdf}
        </button>
      </div>

      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-value">{chart.lagna}</div>
          <div className="kpi-label">{t.kundli.lagna}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-value">{chart.moon_sign}</div>
          <div className="kpi-label">{t.kundli.moonSign}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-value">{chart.sun_sign}</div>
          <div className="kpi-label">{t.kundli.sunSign}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-value" style={{ fontSize: "1.15rem" }}>
            {moon ? `${moon.nakshatra} · P${moon.pada}` : "-"}
          </div>
          <div className="kpi-label">{t.kundli.moonNakshatra}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-value">{chart.ayanamsha}°</div>
          <div className="kpi-label">{t.kundli.ayanamsha}</div>
        </div>
      </div>

      {!chart.time_known && <div className="alert alert-warn">{t.chat.unknownTimeNotice}</div>}

      <div style={{ display: "flex", gap: 10, marginBottom: 16 }}>
        <button
          type="button"
          className={`btn ${style === "wheel" ? "btn-primary" : ""}`}
          onClick={() => setStyle("wheel")}
        >
          {t.kundli.wheel}
        </button>
        <button
          type="button"
          className={`btn ${style === "north" ? "btn-primary" : ""}`}
          onClick={() => setStyle("north")}
        >
          {t.kundli.northIndian}
        </button>
      </div>

      <div className="grid-2" style={{ alignItems: "start", marginBottom: 24 }}>
        <div className="card" style={{ maxWidth: 460 }}>
          {style === "wheel" ? <ZodiacWheelSvg chart={chart} /> : <NorthIndianSvg chart={chart} />}
        </div>

        <div>
          <h2>{t.kundli.planets}</h2>
          <div className="table-wrapper" role="region" aria-label={t.kundli.planets} tabIndex={0}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>{t.kundli.cols.planet}</th>
                  <th>{t.kundli.cols.sign}</th>
                  <th>{t.kundli.cols.house}</th>
                  <th>{t.kundli.cols.nakshatra}</th>
                  <th>{t.kundli.cols.pada}</th>
                </tr>
              </thead>
              <tbody>
                {chart.planets.map((p) => (
                  <tr key={p.planet}>
                    <td>{p.planet}</td>
                    <td>{p.sign}</td>
                    <td>{p.house}</td>
                    <td>{p.nakshatra}</td>
                    <td>{p.pada}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted" style={{ fontSize: "0.86rem", marginTop: 8 }}>
            {chart.birth_local} · {chart.city} · {t.kundli.lagna} {chart.lagna} {chart.lagna_degree}°
          </p>
        </div>
      </div>

      <h2>{t.kundli.doshas}</h2>
      <div className="grid-3">
        {doshas.map((d) => (
          <div key={d.name} className="card">
            <h3 style={{ marginBottom: 8 }}>{d.name}</h3>
            <span className="pill" style={{ marginBottom: 8 }}>
              {d.present ? t.kundli.present : t.kundli.notPresent}
            </span>
            <p className="muted" style={{ fontSize: "0.84rem" }}>
              <code>{d.condition}</code>
            </p>
            <p style={{ marginBottom: 0, fontSize: "0.92rem" }}>{d.summary}</p>
          </div>
        ))}
      </div>
    </div>
  );
}
