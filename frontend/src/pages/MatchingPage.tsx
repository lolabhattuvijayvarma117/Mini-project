import { useState } from "react";
import { api, BirthInput, MatchingResponse, PlaceSelection } from "../api/client";
import { PlacePicker } from "../components/PlacePicker";
import { birthHasResolvedPlace, useApp } from "../context/AppContext";

const DEFAULT_DELHI: PlaceSelection = {
  place_id: 1273294,
  label: "Delhi, Delhi, India",
  lat: 28.65195,
  lon: 77.23149,
  tz: "Asia/Kolkata",
};

const DEFAULT_MUMBAI: PlaceSelection = {
  place_id: 1275339,
  label: "Mumbai, Maharashtra, India",
  lat: 19.07283,
  lon: 72.88261,
  tz: "Asia/Kolkata",
};

interface PartnerState {
  name: string;
  birth_date: string;
  birth_time: string;
  time_known: boolean;
  place: PlaceSelection | null;
}

function birthToPartnerState(b: BirthInput | null, fallbackName: string, fallbackPlace: PlaceSelection): PartnerState {
  if (!b) {
    return {
      name: fallbackName,
      birth_date: "1995-08-15",
      birth_time: "10:30:00",
      time_known: true,
      place: fallbackPlace,
    };
  }
  return {
    name: b.name,
    birth_date: b.birth_date,
    birth_time: b.birth_time,
    time_known: b.time_known,
    place: birthHasResolvedPlace(b)
      ? {
          place_id: b.place_id ?? null,
          label: b.city,
          lat: b.lat ?? fallbackPlace.lat,
          lon: b.lon ?? fallbackPlace.lon,
          tz: b.tz ?? fallbackPlace.tz,
        }
      : null,
  };
}

function partnerToBirthInput(p: PartnerState): BirthInput {
  const pl = p.place!;
  return {
    name: p.name.trim() || "Partner",
    birth_date: p.birth_date,
    birth_time: p.time_known ? p.birth_time : "12:00:00",
    time_known: p.time_known,
    city: pl.label,
    place_id: pl.place_id,
    lat: pl.lat,
    lon: pl.lon,
    tz: pl.tz,
  };
}

function PartnerForm({
  prefix,
  title,
  value,
  onChange,
}: {
  prefix: string;
  title: string;
  value: PartnerState;
  onChange: (next: PartnerState) => void;
}) {
  const { t } = useApp();
  const today = new Date().toISOString().slice(0, 10);

  return (
    <fieldset className="card" style={{ margin: 0 }}>
      <legend style={{ fontWeight: 700, color: "var(--text)", padding: "0 8px" }}>{title}</legend>
      <div className="field">
        <label htmlFor={`${prefix}-name`}>{t.onboarding.nameLabel}</label>
        <input
          id={`${prefix}-name`}
          className="input"
          value={value.name}
          onChange={(e) => onChange({ ...value, name: e.target.value })}
          required
        />
      </div>
      <div className="field">
        <label htmlFor={`${prefix}-date`}>{t.onboarding.dateLabel}</label>
        <input
          id={`${prefix}-date`}
          type="date"
          min="1900-01-01"
          max={today}
          className="input"
          value={value.birth_date}
          onChange={(e) => onChange({ ...value, birth_date: e.target.value })}
          required
        />
      </div>
      <div className="field">
        <label htmlFor={`${prefix}-time`}>{t.onboarding.timeLabel}</label>
        <input
          id={`${prefix}-time`}
          type="time"
          className="input"
          disabled={!value.time_known}
          value={value.birth_time.slice(0, 5)}
          onChange={(e) => onChange({ ...value, birth_time: `${e.target.value}:00` })}
          required={value.time_known}
        />
      </div>
      <label className="checkbox-row" style={{ marginBottom: 12 }}>
        <input
          type="checkbox"
          checked={!value.time_known}
          onChange={(e) => onChange({ ...value, time_known: !e.target.checked })}
        />
        <span>{t.onboarding.unknownTime}</span>
      </label>
      <PlacePicker
        id={`${prefix}-place`}
        label={t.onboarding.cityLabel}
        value={value.place}
        onChange={(place) => onChange({ ...value, place })}
      />
    </fieldset>
  );
}

export function MatchingPage() {
  const { t, birth } = useApp();
  const [partnerA, setPartnerA] = useState<PartnerState>(() =>
    birthToPartnerState(birth, "Partner A", DEFAULT_DELHI)
  );
  const [partnerB, setPartnerB] = useState<PartnerState>(() => ({
    name: "Partner B",
    birth_date: "1994-03-22",
    birth_time: "14:15:00",
    time_known: true,
    place: DEFAULT_MUMBAI,
  }));
  const [result, setResult] = useState<MatchingResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const canCalculate = Boolean(partnerA.place && partnerB.place);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!partnerA.place || !partnerB.place) {
      setError(t.placePicker.pickPlaceRequired);
      return;
    }
    setLoading(true);
    setError(null);
    try {
      const res = await api.calculateMatching(
        partnerToBirthInput(partnerA),
        partnerToBirthInput(partnerB)
      );
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to calculate compatibility.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <h1>{t.matching.title}</h1>
      <p className="muted">{t.matching.subtitle}</p>

      <form onSubmit={handleSubmit} style={{ marginBottom: 22 }}>
        <div className="grid-2" style={{ marginBottom: 16 }}>
          <PartnerForm prefix="pa" title={t.matching.partnerA} value={partnerA} onChange={setPartnerA} />
          <PartnerForm prefix="pb" title={t.matching.partnerB} value={partnerB} onChange={setPartnerB} />
        </div>
        <button type="submit" className="btn btn-primary btn-full" disabled={loading || !canCalculate}>
          {t.matching.calculate}
        </button>
      </form>

      {error && <div className="alert alert-danger">{error}</div>}

      {result && (
        <section>
          <div className="kpi-grid">
            <div className="kpi-card">
              <div className="kpi-value">
                {result.total} / {result.max_total}
              </div>
              <div className="kpi-label">{t.matching.totalScore}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-value" style={{ fontSize: "1.1rem" }}>
                {result.partner_a.moon_sign} · {result.partner_a.nakshatra}
              </div>
              <div className="kpi-label">{result.partner_a.name}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-value" style={{ fontSize: "1.1rem" }}>
                {result.partner_b.moon_sign} · {result.partner_b.nakshatra}
              </div>
              <div className="kpi-label">{result.partner_b.name}</div>
            </div>
          </div>

          <div className="table-wrapper" role="region" aria-label={t.matching.title} tabIndex={0}>
            <table className="data-table">
              <thead>
                <tr>
                  <th>{t.matching.cols.koota}</th>
                  <th>{result.partner_a.name}</th>
                  <th>{result.partner_b.name}</th>
                  <th>{t.matching.cols.score}</th>
                  <th>{t.matching.cols.max}</th>
                  <th>{t.matching.cols.meaning}</th>
                </tr>
              </thead>
              <tbody>
                {result.kootas.map((k) => (
                  <tr key={k.koota}>
                    <th>{k.koota}</th>
                    <td>{k.partner_a}</td>
                    <td>{k.partner_b}</td>
                    <td style={{ color: "var(--text)", fontWeight: 700 }}>{k.score}</td>
                    <td>{k.max}</td>
                    <td>{k.note}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="muted" style={{ fontSize: "0.84rem", marginTop: 8 }}>
            {result.reference}
          </p>
        </section>
      )}
    </div>
  );
}
