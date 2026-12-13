import { useEffect, useState } from "react";
import { api } from "../api/client";
import { useApp } from "../context/AppContext";

export function PrivacyPage() {
  const { t } = useApp();
  const [retentionDays, setRetentionDays] = useState<number | null>(() => {
    const raw = import.meta.env.VITE_RETENTION_DAYS;
    if (!raw) return null;
    const n = Number(raw);
    return Number.isFinite(n) && n > 0 ? n : null;
  });

  useEffect(() => {
    api
      .getConfig()
      .then((cfg) => {
        if (typeof cfg.retention_days === "number" && cfg.retention_days > 0) {
          setRetentionDays(cfg.retention_days);
        }
      })
      .catch(() => {
        /* ignore offline/test fetch failures */
      });
  }, []);

  const contactEmail = (import.meta.env.VITE_CONTACT_EMAIL || "").trim();

  return (
    <article className="card" style={{ maxWidth: 760, margin: "0 auto" }}>
      <h1>{t.privacy.title}</h1>
      <p>{t.privacy.intro}</p>
      <ul>
        {t.privacy.points.map((pt, i) => (
          <li key={i} style={{ marginBottom: 8 }}>{pt}</li>
        ))}
        {retentionDays !== null && (
          <li style={{ marginBottom: 8 }}>
            {t.privacy.retentionNote.replace("{days}", String(retentionDays))}
          </li>
        )}
        {contactEmail && (
          <li style={{ marginBottom: 8 }}>
            {t.privacy.deletionNote.replace("{email}", contactEmail)}
          </li>
        )}
      </ul>
      <h2 style={{ fontSize: "1.15rem", marginTop: 20 }}>{t.privacy.attributionHeading}</h2>
      <p>
        {t.footer.attributionPrefix}{" "}
        <a href="https://www.geonames.org" target="_blank" rel="noopener noreferrer">
          {t.footer.attributionGeoNames}
        </a>
        {t.footer.attributionMiddle}{" "}
        <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">
          {t.footer.attributionLicense}
        </a>
        . {t.privacy.attributionNote}
      </p>
    </article>
  );
}
