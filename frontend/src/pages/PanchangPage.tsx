import { useEffect, useState } from "react";
import { api, PanchangResponse, PlaceSelection } from "../api/client";
import { PlacePicker } from "../components/PlacePicker";
import { birthHasResolvedPlace, useApp } from "../context/AppContext";

const DEFAULT_DELHI: PlaceSelection = {
  place_id: 1273294,
  label: "Delhi, Delhi, India",
  lat: 28.65195,
  lon: 77.23149,
  tz: "Asia/Kolkata",
};

function shiftIsoDate(dateStr: string, deltaDays: number): string {
  const [y, m, d] = dateStr.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + deltaDays));
  return dt.toISOString().slice(0, 10);
}

export function PanchangPage() {
  const { t, birth } = useApp();
  const [place, setPlace] = useState<PlaceSelection | null>(() => {
    if (birth && birthHasResolvedPlace(birth)) {
      return {
        place_id: birth.place_id ?? null,
        label: birth.city,
        lat: birth.lat ?? DEFAULT_DELHI.lat,
        lon: birth.lon ?? DEFAULT_DELHI.lon,
        tz: birth.tz ?? DEFAULT_DELHI.tz,
      };
    }
    return DEFAULT_DELHI;
  });
  const [dateStr, setDateStr] = useState(() => new Date().toISOString().slice(0, 10));
  const [data, setData] = useState<PanchangResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async (targetDate: string, targetPlace: PlaceSelection | null) => {
    if (!targetPlace) return;
    setLoading(true);
    setError(null);
    try {
      const res = await api.getPanchang(targetDate, targetPlace);
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not calculate Panchang.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (place) {
      void load(dateStr, place);
    }
  }, []);

  const rows = data
    ? [
        [t.panchang.fields.vara, data.vara],
        [t.panchang.fields.tithi, data.tithi],
        [t.panchang.fields.paksha, data.paksha],
        [t.panchang.fields.nakshatra, `${data.nakshatra} (Pada ${data.pada})`],
        [t.panchang.fields.nakshatraEnd, data.nakshatra_end_local],
        [t.panchang.fields.yoga, data.yoga],
        [t.panchang.fields.karana, data.karana],
        [t.panchang.fields.ritu, data.ritu],
        [t.panchang.fields.ayan, data.ayan],
        [t.panchang.fields.amanta, data.amanta_month],
        [t.panchang.fields.purnimanta, data.purnimanta_month],
        [t.panchang.fields.shaka, String(data.shaka_samvat)],
        [t.panchang.fields.vikram, String(data.vikram_samvat)],
        [t.panchang.fields.sunrise, data.sunrise_local],
        [t.panchang.fields.sunset, data.sunset_local],
      ]
    : [];

  return (
    <div>
      <h1>{t.panchang.title}</h1>
      <p className="muted">{t.panchang.subtitle}</p>

      <form
        className="card"
        style={{ marginBottom: 20 }}
        onSubmit={(e) => {
          e.preventDefault();
          void load(dateStr, place);
        }}
      >
        <div className="grid-2" style={{ alignItems: "start" }}>
          <PlacePicker
            id="pan-place"
            label={t.panchang.city}
            value={place}
            onChange={(next) => {
              setPlace(next);
              if (next) void load(dateStr, next);
            }}
          />
          <div className="field">
            <label htmlFor="pan-date">{t.panchang.date}</label>
            <input
              id="pan-date"
              type="date"
              className="input"
              value={dateStr}
              onChange={(e) => setDateStr(e.target.value)}
              required
            />
          </div>
        </div>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginTop: 12 }}>
          <button type="submit" className="btn btn-primary" disabled={loading || !place}>
            {t.panchang.calculate}
          </button>
          <button
            type="button"
            className="btn"
            disabled={loading || !place}
            onClick={() => {
              const prev = shiftIsoDate(dateStr, -1);
              setDateStr(prev);
              void load(prev, place);
            }}
          >
            ← {t.panchang.prevDay}
          </button>
          <button
            type="button"
            className="btn"
            disabled={loading || !place}
            onClick={() => {
              const next = shiftIsoDate(dateStr, 1);
              setDateStr(next);
              void load(next, place);
            }}
          >
            {t.panchang.nextDay} →
          </button>
        </div>
      </form>

      {error && <div className="alert alert-danger">{error}</div>}

      {data && (
        <>
          <div className="kpi-grid">
            <div className="kpi-card">
              <div className="kpi-value" style={{ fontSize: "1.1rem" }}>{data.vara}</div>
              <div className="kpi-label">{t.panchang.fields.vara}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-value" style={{ fontSize: "1.1rem" }}>{data.tithi}</div>
              <div className="kpi-label">{t.panchang.fields.tithi}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-value" style={{ fontSize: "1.1rem" }}>{data.nakshatra}</div>
              <div className="kpi-label">{t.panchang.fields.nakshatra}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-value" style={{ fontSize: "1.1rem" }}>{data.sunrise_local} / {data.sunset_local}</div>
              <div className="kpi-label">{t.panchang.fields.sunrise} / {t.panchang.fields.sunset}</div>
            </div>
          </div>

          <div className="table-wrapper" role="region" aria-label={t.panchang.title} tabIndex={0}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>{t.panchang.title}</th>
                  <th>{data.date_local} · {data.city}</th>
                </tr>
              </thead>
              <tbody>
                {rows.map(([label, val]) => (
                  <tr key={label}>
                    <th>{label}</th>
                    <td>{val}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}
