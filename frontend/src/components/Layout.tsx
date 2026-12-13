import { useState } from "react";
import { Link, NavLink, Outlet } from "react-router-dom";
import { Menu, ShoppingBag, Sparkles, X } from "lucide-react";
import { useApp } from "../context/AppContext";
import { OnboardingModal } from "./OnboardingModal";

export function Layout() {
  const { lang, setLang, t, cart, onboardingOpen, placeMigrationFailed } = useApp();
  const [menuOpen, setMenuOpen] = useState(false);
  const cartCount = Object.values(cart).reduce((a, b) => a + b, 0);

  const navItems = [
    { to: "/", label: t.nav.home, end: true },
    { to: "/chat", label: t.nav.chat },
    { to: "/horoscope", label: t.nav.horoscope },
    { to: "/panchang", label: t.nav.panchang },
    { to: "/kundli", label: t.nav.kundli },
    { to: "/matching", label: t.nav.matching },
    { to: "/dasha", label: t.nav.dasha },
    { to: "/shop", label: t.nav.shop },
    { to: "/profile", label: t.nav.profile },
  ];

  return (
    <div className="app-shell">
      <header className="site-header">
        <div className="header-inner">
          <Link to="/" className="brand-link">
            <span className="brand-mark">
              <Sparkles size={18} aria-hidden="true" />
            </span>
            <span>{t.brand}</span>
          </Link>

          <nav className="nav-links" aria-label="Primary">
            {navItems.map((item) => (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.end}
                className="nav-link"
              >
                {item.label}
              </NavLink>
            ))}
          </nav>

          <div className="header-actions">
            <div className="lang-switch" role="group" aria-label="Language">
              <button
                type="button"
                className="lang-btn"
                aria-pressed={lang === "en"}
                onClick={() => setLang("en")}
              >
                EN
              </button>
              <button
                type="button"
                className="lang-btn"
                aria-pressed={lang === "hi"}
                onClick={() => setLang("hi")}
              >
                हिं
              </button>
            </div>

            <Link to="/shop" className="btn" aria-label={t.nav.shop} style={{ minHeight: 40, padding: "6px 10px" }}>
              <ShoppingBag size={17} aria-hidden="true" />
              <span>{cartCount}</span>
            </Link>

            <button
              type="button"
              className="mobile-menu-btn"
              aria-expanded={menuOpen}
              aria-label={t.nav.menuToggle}
              onClick={() => setMenuOpen((v) => !v)}
            >
              {menuOpen ? <X size={20} aria-hidden="true" /> : <Menu size={20} aria-hidden="true" />}
            </button>
          </div>
        </div>

        <nav className={`mobile-drawer ${menuOpen ? "open" : ""}`} aria-label="Mobile navigation">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              className="nav-link"
              onClick={() => setMenuOpen(false)}
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
      </header>

      <main className="main-content">
        {placeMigrationFailed && (
          <div
            className="alert alert-warn"
            role="status"
            style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap", marginBottom: 18 }}
          >
            <span>{t.placePicker.migrationWarning}</span>
            <Link to="/profile" className="btn btn-primary" style={{ minHeight: 36, padding: "6px 14px", textDecoration: "none" }}>
              {t.placePicker.pickPlaceAction}
            </Link>
          </div>
        )}
        <Outlet />
      </main>

      <footer className="site-footer">
        <div>{t.footer.disclaimer}</div>
        <div style={{ marginTop: 6 }}>
          {t.footer.attributionPrefix}{" "}
          <a href="https://www.geonames.org" target="_blank" rel="noopener noreferrer">
            {t.footer.attributionGeoNames}
          </a>
          {t.footer.attributionMiddle}{" "}
          <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">
            {t.footer.attributionLicense}
          </a>
          .
        </div>
        <div className="footer-links">
          <Link to="/privacy">{t.footer.privacy}</Link>
          <Link to="/terms">{t.footer.terms}</Link>
        </div>
      </footer>

      {onboardingOpen && <OnboardingModal />}
    </div>
  );
}
