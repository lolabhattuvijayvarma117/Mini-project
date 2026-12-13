import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";

const SIGN_HI: Record<string, string> = {
  Aries: "मेष", Taurus: "वृषभ", Gemini: "मिथुन", Cancer: "कर्क",
  Leo: "सिंह", Virgo: "कन्या", Libra: "तुला", Scorpio: "वृश्चिक",
  Sagittarius: "धनु", Capricorn: "मकर", Aquarius: "कुंभ", Pisces: "मीन",
};

export function HomePage() {
  const { lang, t, birth, chartResp, setOnboardingOpen } = useApp();
  const [stats, setStats] = useState<{ cities: number; rules: number; topics: number; products: number } | null>(null);

  useEffect(() => {
    api.getStats().then(setStats).catch(() => {});
  }, []);

  const toolCards = [
    { to: "/chat", title: t.home.cards.chatTitle, desc: t.home.cards.chatDesc },
    { to: "/horoscope", title: t.home.cards.horoscopeTitle, desc: t.home.cards.horoscopeDesc },
    { to: "/panchang", title: t.home.cards.panchangTitle, desc: t.home.cards.panchangDesc },
    { to: "/kundli", title: t.home.cards.kundliTitle, desc: t.home.cards.kundliDesc },
    { to: "/matching", title: t.home.cards.matchingTitle, desc: t.home.cards.matchingDesc },
    { to: "/dasha", title: t.home.cards.dashaTitle, desc: t.home.cards.dashaDesc },
    { to: "/shop", title: t.home.cards.shopTitle, desc: t.home.cards.shopDesc },
  ];

  return (
    <div>
      <section className="hero-banner">
        <div className="hero-inner">
          <h1>
            <span className="heading-highlight">{t.home.heroTitle}</span>
          </h1>
          <p>{t.home.heroSub}</p>
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap" }}>
            <Link to="/chat" className="btn btn-primary">
              {t.home.openChat}
            </Link>
            <button type="button" className="btn" onClick={() => setOnboardingOpen(true)}>
              {t.home.startOnboarding}
            </button>
          </div>
        </div>
      </section>

      <section className="kpi-grid" aria-label="Platform statistics">
        <div className="kpi-card">
          <div className="kpi-value">{stats ? stats.cities.toLocaleString() : "—"}</div>
          <div className="kpi-label">{t.home.stats.cities}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-value">{stats ? stats.rules : "100"}</div>
          <div className="kpi-label">{t.home.stats.rules}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-value">{stats ? stats.topics : "12"}</div>
          <div className="kpi-label">{t.home.stats.topics}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-value">{stats ? stats.products : "8"}</div>
          <div className="kpi-label">{t.home.stats.products}</div>
        </div>
      </section>

      {birth && chartResp ? (
        <div className="alert alert-success" style={{ marginBottom: 20, display: "flex", alignItems: "center", gap: 10 }}>
          <span className="online-dot" aria-hidden="true" />
          <span>
            <strong>{t.home.chartReady}:</strong> {chartResp.chart.name} ·{" "}
            {lang === "hi" ? (SIGN_HI[chartResp.chart.lagna] || chartResp.chart.lagna) : chartResp.chart.lagna} {t.kundli.lagna} ·{" "}
            {lang === "hi" ? (SIGN_HI[chartResp.chart.moon_sign] || chartResp.chart.moon_sign) : chartResp.chart.moon_sign} {t.kundli.moonSign} ({chartResp.chart.city})
          </span>
        </div>
      ) : (
        <div className="alert" style={{ marginBottom: 20 }}>
          {t.home.noProfile}
        </div>
      )}

      <h2>{t.home.toolsHeading}</h2>
      <div className="grid-3">
        {toolCards.map((c) => (
          <Link key={c.to} to={c.to} className="card card-hover" style={{ textDecoration: "none" }}>
            <h3 style={{ marginBottom: 8 }}>{c.title}</h3>
            <p className="muted" style={{ margin: 0, fontSize: "0.92rem" }}>
              {c.desc}
            </p>
          </Link>
        ))}
      </div>
    </div>
  );
}
