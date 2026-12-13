import React, { createContext, useContext, useEffect, useRef, useState } from "react";
import { api, BirthInput, ChartResponse, ChatReply, Language } from "../api/client";
import en from "../locales/en.json";
import hi from "../locales/hi.json";
import { migrateLegacyBirth } from "../utils/profileMigration";

export interface StoredChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  reply?: ChatReply;
}

const STORAGE_KEYS = {
  lang: "jyoti_lang",
  birth: "jyoti_birth",
  onboarded: "jyoti_onboarded",
  chat: "jyoti_chat_history",
  topics: "jyoti_latest_topics",
  cart: "jyoti_cart",
};

const LOCALES = { en, hi };

const CHART_CACHE_KEY = "jyoti_chart_cache";

function birthSignature(b: BirthInput): string {
  return JSON.stringify({
    n: b.name,
    d: b.birth_date,
    t: b.birth_time,
    k: b.time_known,
    c: b.city,
    p: b.place_id ?? null,
    lat: b.lat ?? null,
    lon: b.lon ?? null,
    tz: b.tz ?? null,
  });
}

export function birthHasResolvedPlace(b: BirthInput | null): boolean {
  if (!b) return false;
  if (b.place_id !== undefined && b.place_id !== null) return true;
  return b.lat !== undefined && b.lon !== undefined && Boolean(b.tz);
}

interface AppContextValue {
  lang: Language;
  setLang: (lang: Language) => void;
  t: typeof en;
  birth: BirthInput | null;
  placeMigrationFailed: boolean;
  chartResp: ChartResponse | null;
  chartLoading: boolean;
  chartError: string | null;
  saveBirth: (next: BirthInput) => Promise<void>;
  onboarded: boolean;
  setOnboarded: (v: boolean) => void;
  onboardingOpen: boolean;
  setOnboardingOpen: (v: boolean) => void;
  chatMessages: StoredChatMessage[];
  setChatMessages: React.Dispatch<React.SetStateAction<StoredChatMessage[]>>;
  latestTopics: string[];
  setLatestTopics: React.Dispatch<React.SetStateAction<string[]>>;
  clearChat: () => void;
  cart: Record<string, number>;
  addToCart: (productId: string) => void;
  setCartQty: (productId: string, qty: number) => void;
  clearCart: () => void;
  deleteAllLocalData: () => void;
}

const AppContext = createContext<AppContextValue | null>(null);

function readJson<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [lang, setLangState] = useState<Language>(() => {
    const saved = localStorage.getItem(STORAGE_KEYS.lang);
    return saved === "hi" ? "hi" : "en";
  });
  const [birth, setBirth] = useState<BirthInput | null>(() => readJson<BirthInput | null>(STORAGE_KEYS.birth, null));
  const [placeMigrationFailed, setPlaceMigrationFailed] = useState<boolean>(false);
  const migrationAttemptedRef = useRef<boolean>(false);

  const [onboarded, setOnboardedState] = useState<boolean>(() => localStorage.getItem(STORAGE_KEYS.onboarded) === "1");
  const [onboardingOpen, setOnboardingOpen] = useState<boolean>(() => {
    const hasBirth = Boolean(localStorage.getItem(STORAGE_KEYS.birth));
    const isDone = localStorage.getItem(STORAGE_KEYS.onboarded) === "1";
    return !hasBirth && !isDone;
  });
  const [chartResp, setChartResp] = useState<ChartResponse | null>(null);
  const [chartLoading, setChartLoading] = useState<boolean>(false);
  const [chartError, setChartError] = useState<string | null>(null);
  const [chatMessages, setChatMessages] = useState<StoredChatMessage[]>(() =>
    readJson<StoredChatMessage[]>(STORAGE_KEYS.chat, [])
  );
  const [latestTopics, setLatestTopics] = useState<string[]>(() => readJson<string[]>(STORAGE_KEYS.topics, []));
  const [cart, setCart] = useState<Record<string, number>>(() => readJson<Record<string, number>>(STORAGE_KEYS.cart, {}));

  const setLang = (next: Language) => {
    setLangState(next);
    localStorage.setItem(STORAGE_KEYS.lang, next);
    document.documentElement.lang = next;
  };

  useEffect(() => {
    document.documentElement.lang = lang;
  }, [lang]);

  const setOnboarded = (v: boolean) => {
    setOnboardedState(v);
    localStorage.setItem(STORAGE_KEYS.onboarded, v ? "1" : "0");
  };

  const fetchChart = async (b: BirthInput) => {
    const sig = birthSignature(b);
    try {
      const rawCache = sessionStorage.getItem(CHART_CACHE_KEY);
      if (rawCache) {
        const parsed = JSON.parse(rawCache) as { sig?: string; data?: ChartResponse };
        if (parsed.sig === sig && parsed.data) {
          setChartResp(parsed.data);
          setChartError(null);
          return;
        }
      }
    } catch {
      /* ignore sessionStorage read errors */
    }
    setChartLoading(true);
    setChartError(null);
    try {
      const resp = await api.calculateChart(b);
      setChartResp(resp);
      try {
        sessionStorage.setItem(CHART_CACHE_KEY, JSON.stringify({ sig, data: resp }));
      } catch {
        /* ignore sessionStorage write errors */
      }
    } catch (err) {
      setChartError(err instanceof Error ? err.message : "Could not calculate chart.");
    } finally {
      setChartLoading(false);
    }
  };

  useEffect(() => {
    if (!birth) {
      setChartResp(null);
      return;
    }
    if (!birthHasResolvedPlace(birth) && !migrationAttemptedRef.current) {
      migrationAttemptedRef.current = true;
      void migrateLegacyBirth(birth).then((res) => {
        if (res.migrated && res.birth) {
          localStorage.setItem(STORAGE_KEYS.birth, JSON.stringify(res.birth));
          setPlaceMigrationFailed(false);
          setBirth(res.birth);
        } else if (res.needsPlace) {
          setPlaceMigrationFailed(true);
          setChartResp(null);
        }
      });
      return;
    }
    if (birthHasResolvedPlace(birth)) {
      void fetchChart(birth);
    }
  }, [birth]);

  const saveBirth = async (next: BirthInput) => {
    localStorage.setItem(STORAGE_KEYS.birth, JSON.stringify(next));
    setPlaceMigrationFailed(false);
    setBirth(next);
    setOnboarded(true);
    setOnboardingOpen(false);
    await fetchChart(next);
  };

  useEffect(() => {
    localStorage.setItem(STORAGE_KEYS.chat, JSON.stringify(chatMessages));
  }, [chatMessages]);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEYS.topics, JSON.stringify(latestTopics));
  }, [latestTopics]);

  useEffect(() => {
    localStorage.setItem(STORAGE_KEYS.cart, JSON.stringify(cart));
  }, [cart]);

  const clearChat = () => {
    setChatMessages([]);
    setLatestTopics([]);
    localStorage.removeItem(STORAGE_KEYS.chat);
    localStorage.removeItem(STORAGE_KEYS.topics);
  };

  const addToCart = (productId: string) => {
    setCart((prev) => ({ ...prev, [productId]: (prev[productId] || 0) + 1 }));
  };

  const setCartQty = (productId: string, qty: number) => {
    setCart((prev) => {
      const copy = { ...prev };
      if (qty <= 0) {
        delete copy[productId];
      } else {
        copy[productId] = qty;
      }
      return copy;
    });
  };

  const clearCart = () => {
    setCart({});
    localStorage.removeItem(STORAGE_KEYS.cart);
  };

  const deleteAllLocalData = () => {
    Object.values(STORAGE_KEYS).forEach((k) => localStorage.removeItem(k));
    try {
      sessionStorage.removeItem(CHART_CACHE_KEY);
    } catch {
      /* ignore */
    }
    setBirth(null);
    setPlaceMigrationFailed(false);
    setChartResp(null);
    setChatMessages([]);
    setLatestTopics([]);
    setCart({});
    setOnboardedState(false);
  };

  return (
    <AppContext.Provider
      value={{
        lang,
        setLang,
        t: LOCALES[lang],
        birth,
        placeMigrationFailed,
        chartResp,
        chartLoading,
        chartError,
        saveBirth,
        onboarded,
        setOnboarded,
        onboardingOpen,
        setOnboardingOpen,
        chatMessages,
        setChatMessages,
        latestTopics,
        setLatestTopics,
        clearChat,
        cart,
        addToCart,
        setCartQty,
        clearCart,
        deleteAllLocalData,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside AppProvider");
  return ctx;
}
