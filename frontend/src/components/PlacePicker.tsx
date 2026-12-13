import { useEffect, useId, useMemo, useRef, useState } from "react";
import { api, PlaceCountry, PlaceItem, PlaceSelection, PlaceState } from "../api/client";
import { useApp } from "../context/AppContext";

export interface PlacePickerProps {
  id?: string;
  label?: string;
  value: PlaceSelection | null;
  onChange: (place: PlaceSelection | null) => void;
  defaultCountry?: string;
}

const FALLBACK_COUNTRIES: PlaceCountry[] = [{ code: "IN", name: "India" }];
let cachedCountries: PlaceCountry[] | null = null;
const cachedStatesByCountry: Record<string, PlaceState[]> = {};
const cachedPopularByCountry: Record<string, PlaceItem[]> = {};

const DEFAULT_POPULAR_FALLBACK: PlaceItem[] = [
  { id: 1273294, label: "Delhi, Delhi, India", ascii_name: "Delhi", lat: 28.65195, lon: 77.23149, tz: "Asia/Kolkata", country_code: "IN" },
  { id: 1275339, label: "Mumbai, Maharashtra, India", ascii_name: "Mumbai", lat: 19.07283, lon: 72.88261, tz: "Asia/Kolkata", country_code: "IN" },
  { id: 1277333, label: "Bengaluru, Karnataka, India", ascii_name: "Bengaluru", lat: 12.97194, lon: 77.59369, tz: "Asia/Kolkata", country_code: "IN" },
  { id: 1264527, label: "Chennai, Tamil Nadu, India", ascii_name: "Chennai", lat: 13.08784, lon: 80.27847, tz: "Asia/Kolkata", country_code: "IN" },
  { id: 1275004, label: "Kolkata, West Bengal, India", ascii_name: "Kolkata", lat: 22.56263, lon: 88.36304, tz: "Asia/Kolkata", country_code: "IN" },
  { id: 1269843, label: "Hyderabad, Telangana, India", ascii_name: "Hyderabad", lat: 17.38405, lon: 78.45636, tz: "Asia/Kolkata", country_code: "IN" },
];

export function isValidIanaTimezone(tz: string): boolean {
  const clean = tz.trim();
  if (!clean) return false;
  try {
    Intl.DateTimeFormat(undefined, { timeZone: clean });
    return true;
  } catch {
    return false;
  }
}

export function PlacePicker({
  id,
  label,
  value,
  onChange,
  defaultCountry = "IN",
}: PlacePickerProps) {
  const autoId = useId();
  const baseId = id || `place-${autoId}`;
  const { t } = useApp();

  const [country, setCountry] = useState(defaultCountry);
  const [countries, setCountries] = useState<PlaceCountry[]>(cachedCountries || FALLBACK_COUNTRIES);
  const [stateCode, setStateCode] = useState("");
  const [states, setStates] = useState<PlaceState[]>(cachedStatesByCountry[defaultCountry] || []);
  const [popular, setPopular] = useState<PlaceItem[]>(
    cachedPopularByCountry[defaultCountry] || DEFAULT_POPULAR_FALLBACK
  );

  const [query, setQuery] = useState("");
  const [results, setResults] = useState<PlaceItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [hasSearched, setHasSearched] = useState(false);
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [activeIdx, setActiveIdx] = useState(-1);

  const [manualOpen, setManualOpen] = useState(false);
  const [manualLabel, setManualLabel] = useState("");
  const [manualLat, setManualLat] = useState("");
  const [manualLon, setManualLon] = useState("");
  const [manualTz, setManualTz] = useState("Asia/Kolkata");
  const [manualError, setManualError] = useState<string | null>(null);

  const debounceRef = useRef<number | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    if (cachedCountries) return;
    api
      .getPlaceCountries()
      .then((list) => {
        if (Array.isArray(list) && list.length > 0) {
          cachedCountries = list;
          setCountries(list);
        }
      })
      .catch(() => {
        // Keep fallback countries
      });
  }, []);

  useEffect(() => {
    if (country === "ALL") {
      setStates([]);
    } else if (cachedStatesByCountry[country]) {
      setStates(cachedStatesByCountry[country]);
    } else {
      api
        .getPlaceStates(country)
        .then((list) => {
          if (Array.isArray(list)) {
            cachedStatesByCountry[country] = list;
            setStates(list);
          }
        })
        .catch(() => {
          setStates([]);
        });
    }

    const popKey = country === "ALL" ? "ALL" : country;
    if (cachedPopularByCountry[popKey]) {
      setPopular(cachedPopularByCountry[popKey]);
    } else {
      api
        .getPopularPlaces(popKey === "ALL" ? undefined : popKey, 8)
        .then((list) => {
          if (Array.isArray(list) && list.length > 0) {
            cachedPopularByCountry[popKey] = list;
            setPopular(list);
          } else if (country !== "IN") {
            setPopular([]);
          }
        })
        .catch(() => {
          // Keep current popular list on error
        });
    }
  }, [country]);

  useEffect(() => {
    if (value !== null) {
      return;
    }
    const trimmed = query.trim();
    if (debounceRef.current) {
      window.clearTimeout(debounceRef.current);
      debounceRef.current = null;
    }
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }

    if (trimmed.length < 2) {
      setResults([]);
      setLoading(false);
      setHasSearched(false);
      setDropdownOpen(false);
      setActiveIdx(-1);
      return;
    }

    setLoading(true);
    setDropdownOpen(true);

    debounceRef.current = window.setTimeout(() => {
      const ctrl = new AbortController();
      abortRef.current = ctrl;
      api
        .searchPlaces({
          q: trimmed,
          state: stateCode,
          country,
          limit: 15,
          signal: ctrl.signal,
        })
        .then((list) => {
          setResults(list);
          setHasSearched(true);
          setLoading(false);
          setDropdownOpen(true);
          setActiveIdx(list.length > 0 ? 0 : -1);
        })
        .catch((err) => {
          if (err instanceof DOMException && err.name === "AbortError") {
            return;
          }
          setResults([]);
          setHasSearched(true);
          setLoading(false);
        });
    }, 250);

    return () => {
      if (debounceRef.current) {
        window.clearTimeout(debounceRef.current);
      }
      if (abortRef.current) {
        abortRef.current.abort();
      }
    };
  }, [query, stateCode, country, value]);

  const timezonesList = useMemo(() => {
    try {
      const intlAny = Intl as unknown as { supportedValuesOf?: (key: string) => string[] };
      if (typeof intlAny.supportedValuesOf === "function") {
        return intlAny.supportedValuesOf("timeZone");
      }
    } catch {
      // ignore
    }
    return ["Asia/Kolkata", "Asia/Kathmandu", "Asia/Dubai", "Europe/London", "America/New_York"];
  }, []);

  const selectItem = (item: PlaceItem) => {
    onChange({
      place_id: item.id,
      label: item.label,
      lat: item.lat,
      lon: item.lon,
      tz: item.tz,
    });
    setQuery("");
    setResults([]);
    setHasSearched(false);
    setDropdownOpen(false);
    setActiveIdx(-1);
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown") {
      if (results.length > 0) {
        e.preventDefault();
        setDropdownOpen(true);
        setActiveIdx((prev) => (prev + 1) % results.length);
      }
    } else if (e.key === "ArrowUp") {
      if (results.length > 0) {
        e.preventDefault();
        setDropdownOpen(true);
        setActiveIdx((prev) => (prev <= 0 ? results.length - 1 : prev - 1));
      }
    } else if (e.key === "Enter") {
      if (dropdownOpen && results.length > 0) {
        e.preventDefault();
        const chosen = results[activeIdx >= 0 ? activeIdx : 0];
        if (chosen) selectItem(chosen);
      }
    } else if (e.key === "Escape") {
      setDropdownOpen(false);
    }
  };

  const handleApplyManual = () => {
    const latNum = Number(manualLat.trim());
    const lonNum = Number(manualLon.trim());
    const tzClean = manualTz.trim();
    if (!manualLat.trim() || !Number.isFinite(latNum) || latNum < -90 || latNum > 90) {
      setManualError(t.placePicker.invalidLat);
      return;
    }
    if (!manualLon.trim() || !Number.isFinite(lonNum) || lonNum < -180 || lonNum > 180) {
      setManualError(t.placePicker.invalidLon);
      return;
    }
    if (!isValidIanaTimezone(tzClean)) {
      setManualError(t.placePicker.invalidTz);
      return;
    }
    setManualError(null);
    const labelText = manualLabel.trim() || `${latNum.toFixed(2)}, ${lonNum.toFixed(2)}`;
    onChange({
      place_id: null,
      label: labelText,
      lat: latNum,
      lon: lonNum,
      tz: tzClean,
    });
    setManualOpen(false);
  };

  if (value !== null) {
    return (
      <div className="field">
        {label && <label>{label}</label>}
        <div className="place-selected-card" data-testid={`${baseId}-selected`}>
          <div style={{ minWidth: 0 }}>
            <div style={{ fontWeight: 700, wordBreak: "break-word" }}>{value.label}</div>
            <div className="place-option-sub">
              {value.lat.toFixed(2)}°, {value.lon.toFixed(2)}° · {value.tz}
            </div>
          </div>
          <button
            type="button"
            className="btn"
            style={{ minHeight: 38, padding: "6px 12px", flexShrink: 0 }}
            onClick={() => onChange(null)}
          >
            {t.placePicker.change}
          </button>
        </div>
      </div>
    );
  }

  const showListbox = dropdownOpen && query.trim().length >= 2;

  return (
    <div className="place-picker">
      {label && <div style={{ fontWeight: 600, fontSize: "0.9rem" }}>{label}</div>}

      {popular.length > 0 && (
        <div>
          <div className="muted" style={{ fontSize: "0.82rem", marginBottom: 6 }}>
            {t.placePicker.popularLabel}
          </div>
          <div className="place-popular-row" role="group" aria-label={t.placePicker.popularLabel}>
            {popular.slice(0, 8).map((item) => (
              <button
                key={item.id}
                type="button"
                className="chip-btn place-chip-compact"
                onClick={() => selectItem(item)}
              >
                {item.legacy_name || item.ascii_name || item.name}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="grid-2" style={{ gap: 10 }}>
        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor={`${baseId}-country`}>{t.placePicker.countryLabel}</label>
          <select
            id={`${baseId}-country`}
            className="input"
            value={country}
            onChange={(e) => {
              setCountry(e.target.value);
              setStateCode("");
              setResults([]);
              setHasSearched(false);
            }}
          >
            <option value="ALL">{t.placePicker.allCountries}</option>
            {countries.map((c) => (
              <option key={c.code} value={c.code}>
                {c.name}
              </option>
            ))}
          </select>
        </div>

        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor={`${baseId}-state`}>{t.placePicker.stateLabel}</label>
          <select
            id={`${baseId}-state`}
            className="input"
            value={stateCode}
            disabled={country === "ALL" || states.length === 0}
            onChange={(e) => setStateCode(e.target.value)}
          >
            <option value="">{t.placePicker.allStates}</option>
            {states.map((s) => (
              <option key={s.code} value={s.code}>
                {s.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div className="field place-combobox-wrap" style={{ marginBottom: 0 }}>
        <label htmlFor={baseId}>{t.placePicker.searchLabel}</label>
        <input
          id={baseId}
          type="text"
          className="input"
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={showListbox}
          aria-controls={`${baseId}-listbox`}
          aria-activedescendant={showListbox && activeIdx >= 0 ? `${baseId}-opt-${activeIdx}` : undefined}
          placeholder={t.placePicker.searchPlaceholder}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          onKeyDown={handleKeyDown}
          autoComplete="off"
        />

        {showListbox && (
          <div id={`${baseId}-listbox`} role="listbox" className="place-listbox" aria-label={t.placePicker.searchLabel}>
            {loading && (
              <div className="place-option" role="status" style={{ cursor: "default" }}>
                {t.placePicker.searching}
              </div>
            )}
            {!loading && hasSearched && results.length === 0 && (
              <div className="place-option muted" role="status" style={{ cursor: "default" }}>
                {t.placePicker.noMatch}
              </div>
            )}
            {!loading &&
              results.map((item, idx) => {
                const sub = [item.district, item.state, item.country].filter(Boolean).join(", ");
                return (
                  <div
                    key={item.id}
                    id={`${baseId}-opt-${idx}`}
                    role="option"
                    aria-selected={idx === activeIdx}
                    className="place-option"
                    onMouseDown={(e) => {
                      e.preventDefault();
                      selectItem(item);
                    }}
                    onMouseEnter={() => setActiveIdx(idx)}
                  >
                    <div style={{ fontWeight: 600 }}>{item.ascii_name || item.name}</div>
                    {sub && <div className="place-option-sub">{sub}</div>}
                  </div>
                );
              })}
          </div>
        )}
      </div>

      <div>
        <button
          type="button"
          className="btn"
          style={{ minHeight: 36, padding: "4px 12px", fontSize: "0.84rem" }}
          aria-expanded={manualOpen}
          aria-controls={`${baseId}-manual`}
          onClick={() => setManualOpen((v) => !v)}
        >
          {t.placePicker.cantFind}
        </button>

        {manualOpen && (
          <div id={`${baseId}-manual`} className="place-manual-box" style={{ marginTop: 8 }}>
            <p className="muted" style={{ marginTop: 0, marginBottom: 10, fontSize: "0.86rem" }}>
              {t.placePicker.manualIntro}
            </p>
            <div className="field">
              <label htmlFor={`${baseId}-manual-label`}>{t.placePicker.manualLabel}</label>
              <input
                id={`${baseId}-manual-label`}
                type="text"
                className="input"
                value={manualLabel}
                onChange={(e) => setManualLabel(e.target.value)}
              />
            </div>
            <div className="grid-2" style={{ gap: 10 }}>
              <div className="field">
                <label htmlFor={`${baseId}-manual-lat`}>{t.placePicker.manualLat}</label>
                <input
                  id={`${baseId}-manual-lat`}
                  type="number"
                  step="any"
                  className="input"
                  value={manualLat}
                  onChange={(e) => setManualLat(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor={`${baseId}-manual-lon`}>{t.placePicker.manualLon}</label>
                <input
                  id={`${baseId}-manual-lon`}
                  type="number"
                  step="any"
                  className="input"
                  value={manualLon}
                  onChange={(e) => setManualLon(e.target.value)}
                />
              </div>
            </div>
            <div className="field">
              <label htmlFor={`${baseId}-manual-tz`}>{t.placePicker.manualTz}</label>
              <input
                id={`${baseId}-manual-tz`}
                type="text"
                list={`${baseId}-tz-list`}
                className="input"
                value={manualTz}
                onChange={(e) => setManualTz(e.target.value)}
              />
              <datalist id={`${baseId}-tz-list`}>
                {timezonesList.map((z) => (
                  <option key={z} value={z} />
                ))}
              </datalist>
            </div>
            {manualError && (
              <div className="alert alert-danger" style={{ marginBottom: 10 }}>
                {manualError}
              </div>
            )}
            <button type="button" className="btn btn-primary" onClick={handleApplyManual}>
              {t.placePicker.useCoords}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
