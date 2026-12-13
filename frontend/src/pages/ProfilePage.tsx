import { useEffect, useState } from "react";
import { Language, PlaceSelection } from "../api/client";
import { PlacePicker } from "../components/PlacePicker";
import { birthHasResolvedPlace, useApp } from "../context/AppContext";

const DEFAULT_DELHI: PlaceSelection = {
  place_id: 1273294,
  label: "Delhi, Delhi, India",
  lat: 28.65195,
  lon: 77.23149,
  tz: "Asia/Kolkata",
};

function placeFromBirth(birth: ReturnType<typeof useApp>["birth"]): PlaceSelection | null {
  if (!birth) return DEFAULT_DELHI;
  if (!birthHasResolvedPlace(birth)) return null;
  return {
    place_id: birth.place_id ?? null,
    label: birth.city,
    lat: birth.lat ?? DEFAULT_DELHI.lat,
    lon: birth.lon ?? DEFAULT_DELHI.lon,
    tz: birth.tz ?? DEFAULT_DELHI.tz,
  };
}

export function ProfilePage() {
  const { lang, setLang, t, birth, saveBirth, deleteAllLocalData, placeMigrationFailed } = useApp();
  const [name, setName] = useState(birth?.name || "Asha");
  const [birthDate, setBirthDate] = useState(birth?.birth_date || "1995-08-15");
  const [birthTime, setBirthTime] = useState(birth?.birth_time ? birth.birth_time.slice(0, 5) : "10:30");
  const [timeKnown, setTimeKnown] = useState(birth ? birth.time_known : true);
  const [place, setPlace] = useState<PlaceSelection | null>(() => placeFromBirth(birth));
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (birth && birthHasResolvedPlace(birth)) {
      setName(birth.name);
      setBirthDate(birth.birth_date);
      setBirthTime(birth.birth_time.slice(0, 5));
      setTimeKnown(birth.time_known);
      setPlace(placeFromBirth(birth));
    } else if (placeMigrationFailed) {
      setPlace(null);
    }
  }, [birth, placeMigrationFailed]);

  const today = new Date().toISOString().slice(0, 10);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!place) {
      setError(t.placePicker.pickPlaceRequired);
      return;
    }
    setError(null);
    setStatusMsg(null);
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
      setStatusMsg(t.profile.saved);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save profile.");
    }
  };

  return (
    <div style={{ maxWidth: 680, margin: "0 auto" }}>
      <h1>{t.profile.title}</h1>
      <p className="muted">{t.profile.subtitle}</p>

      <div className="card" style={{ marginBottom: 18 }}>
        <div className="field">
          <label>{t.profile.languageLabel}</label>
          <div style={{ display: "flex", gap: 10 }}>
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
        </div>

        <form onSubmit={handleSave}>
          <div className="field">
            <label htmlFor="prof-name">{t.onboarding.nameLabel}</label>
            <input
              id="prof-name"
              className="input"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
          </div>
          <div className="grid-2">
            <div className="field">
              <label htmlFor="prof-date">{t.onboarding.dateLabel}</label>
              <input
                id="prof-date"
                type="date"
                min="1900-01-01"
                max={today}
                className="input"
                value={birthDate}
                onChange={(e) => setBirthDate(e.target.value)}
                required
              />
            </div>
            <div className="field">
              <label htmlFor="prof-time">{t.onboarding.timeLabel}</label>
              <input
                id="prof-time"
                type="time"
                className="input"
                disabled={!timeKnown}
                value={birthTime}
                onChange={(e) => setBirthTime(e.target.value)}
                required={timeKnown}
              />
            </div>
          </div>
          <label className="checkbox-row" style={{ marginBottom: 14 }}>
            <input
              type="checkbox"
              checked={!timeKnown}
              onChange={(e) => setTimeKnown(!e.target.checked)}
            />
            <span>{t.onboarding.unknownTime}</span>
          </label>
          <div style={{ marginBottom: 14 }}>
            <PlacePicker id="prof-place" label={t.onboarding.cityLabel} value={place} onChange={setPlace} />
          </div>

          {error && <div className="alert alert-danger">{error}</div>}
          {statusMsg && <div className="alert alert-success">{statusMsg}</div>}
          <button type="submit" className="btn btn-primary btn-full" disabled={!place}>
            {t.profile.save}
          </button>
        </form>
      </div>

      <div className="card">
        <button
          type="button"
          className="btn btn-danger"
          onClick={() => {
            deleteAllLocalData();
            setName("");
            setBirthDate("1995-08-15");
            setBirthTime("10:30");
            setTimeKnown(true);
            setPlace(null);
            setStatusMsg(t.profile.deleted);
          }}
        >
          {t.profile.deleteBtn}
        </button>
      </div>
    </div>
  );
}
