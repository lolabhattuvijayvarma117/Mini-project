import { useState } from "react";
import { Language, PlaceSelection } from "../api/client";
import { birthHasResolvedPlace, useApp } from "../context/AppContext";
import { PlacePicker } from "./PlacePicker";

export function OnboardingModal() {
  const { lang, setLang, t, birth, saveBirth, setOnboarded, setOnboardingOpen } = useApp();
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [name, setName] = useState(birth?.name || "Asha");
  const [birthDate, setBirthDate] = useState(birth?.birth_date || "1995-08-15");
  const [birthTime, setBirthTime] = useState(birth?.birth_time ? birth.birth_time.slice(0, 5) : "10:30");
  const [timeKnown, setTimeKnown] = useState(birth ? birth.time_known : true);
  const [place, setPlace] = useState<PlaceSelection | null>(() => {
    if (birth && birthHasResolvedPlace(birth)) {
      return {
        place_id: birth.place_id ?? null,
        label: birth.city,
        lat: birth.lat ?? 28.65195,
        lon: birth.lon ?? 77.23149,
        tz: birth.tz ?? "Asia/Kolkata",
      };
    }
    return null;
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const today = new Date().toISOString().slice(0, 10);

  const handleFinish = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!place) {
      setError(t.placePicker.pickPlaceRequired);
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await saveBirth({
        name: name.trim() || "Guest",
        birth_date: birthDate,
        birth_time: timeKnown ? `${birthTime.slice(0, 5)}:00` : "12:00:00",
        time_known: timeKnown,
        city: place.label,
        place_id: place.place_id,
        lat: place.lat,
        lon: place.lon,
        tz: place.tz,
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save birth details.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="onboarding-title">
      <div className="modal-panel">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8 }}>
          <h2 id="onboarding-title" className="display-title" style={{ margin: 0, fontSize: "1.8rem" }}>
            {t.onboarding.title}
          </h2>
          <button
            type="button"
            className="btn"
            style={{ minHeight: 36, padding: "4px 10px", fontSize: "0.84rem" }}
            onClick={() => {
              setOnboarded(true);
              setOnboardingOpen(false);
            }}
          >
            {t.onboarding.skip}
          </button>
        </div>
        <p className="muted" style={{ marginTop: 0, marginBottom: 16 }}>
          {t.onboarding.subtitle}
        </p>

        {step === 1 && (
          <div>
            <h3 style={{ fontSize: "1.02rem" }}>{t.onboarding.step1Title}</h3>
            <div className="grid-2" style={{ marginBottom: 16 }}>
              {(["en", "hi"] as Language[]).map((code) => (
                <button
                  key={code}
                  type="button"
                  className={`btn ${lang === code ? "btn-primary" : ""}`}
                  onClick={() => setLang(code)}
                >
                  {code === "en" ? "English" : "हिन्दी (Hindi)"}
                </button>
              ))}
            </div>
            <button type="button" className="btn btn-primary btn-full" onClick={() => setStep(2)}>
              {t.onboarding.next}
            </button>
          </div>
        )}

        {step === 2 && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              setStep(3);
            }}
          >
            <h3 style={{ fontSize: "1.02rem" }}>{t.onboarding.step2Title}</h3>
            <div className="field">
              <label htmlFor="ob-name">{t.onboarding.nameLabel}</label>
              <input
                id="ob-name"
                type="text"
                className="input"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </div>
            <div className="field">
              <label htmlFor="ob-date">{t.onboarding.dateLabel}</label>
              <input
                id="ob-date"
                type="date"
                className="input"
                min="1900-01-01"
                max={today}
                value={birthDate}
                onChange={(e) => setBirthDate(e.target.value)}
                required
              />
            </div>
            <div className="field">
              <label htmlFor="ob-time">{t.onboarding.timeLabel}</label>
              <input
                id="ob-time"
                type="time"
                className="input"
                value={birthTime}
                disabled={!timeKnown}
                onChange={(e) => setBirthTime(e.target.value)}
                required={timeKnown}
              />
            </div>
            <label className="checkbox-row" style={{ marginBottom: 16 }}>
              <input
                type="checkbox"
                checked={!timeKnown}
                onChange={(e) => setTimeKnown(!e.target.checked)}
              />
              <span>{t.onboarding.unknownTime}</span>
            </label>
            <div style={{ display: "flex", gap: 10 }}>
              <button type="button" className="btn" onClick={() => setStep(1)}>
                {t.onboarding.back}
              </button>
              <button type="submit" className="btn btn-primary" style={{ flex: 1 }}>
                {t.onboarding.next}
              </button>
            </div>
          </form>
        )}

        {step === 3 && (
          <form onSubmit={handleFinish}>
            <h3 style={{ fontSize: "1.02rem" }}>{t.onboarding.step3Title}</h3>
            <div style={{ marginBottom: 14 }}>
              <PlacePicker id="ob-place" value={place} onChange={setPlace} />
            </div>
            {error && <div className="alert alert-danger">{error}</div>}
            <div style={{ display: "flex", gap: 10 }}>
              <button type="button" className="btn" onClick={() => setStep(2)}>
                {t.onboarding.back}
              </button>
              <button
                type="submit"
                className="btn btn-primary"
                style={{ flex: 1 }}
                disabled={submitting || !place}
              >
                {t.onboarding.finish}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
