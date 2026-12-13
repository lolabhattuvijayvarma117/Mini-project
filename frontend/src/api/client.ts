export type Language = "en" | "hi";

export interface PlaceItem {
  id: number;
  geonameid?: number;
  name?: string;
  ascii_name?: string;
  label: string;
  district?: string;
  state?: string;
  state_code?: string;
  country_code?: string;
  country?: string;
  lat: number;
  lon: number;
  tz: string;
  population?: number;
  legacy_name?: string;
}

export interface PlaceState {
  code: string;
  name: string;
  type: string;
}

export interface PlaceCountry {
  code: string;
  name: string;
}

export interface PlaceSelection {
  place_id: number | null;
  label: string;
  lat: number;
  lon: number;
  tz: string;
}

export interface BirthInput {
  name: string;
  birth_date: string;
  birth_time: string;
  time_known: boolean;
  city: string;
  place_id?: number | null;
  lat?: number;
  lon?: number;
  tz?: string;
}

export interface PlanetPlacement {
  planet: string;
  longitude: number;
  sign: string;
  house: number;
  nakshatra: string;
  pada: number;
}

export interface DashaSubPeriod {
  lord: string;
  years: number;
  start: string;
  end: string;
}

export interface DashaPeriod {
  lord: string;
  years: number;
  start: string;
  end: string;
  antardashas: DashaSubPeriod[];
}

export interface ChartData {
  name: string;
  birth_local: string;
  time_known: boolean;
  city: string;
  ayanamsha: number;
  lagna: string;
  lagna_degree: number;
  moon_sign: string;
  moon_longitude?: number;
  sun_sign: string;
  planets: PlanetPlacement[];
  house_of: Record<string, number>;
  sign_of: Record<string, string>;
  mahadasha: string | null;
  antardasha: string | null;
  dasha_timeline: DashaPeriod[];
}

export interface DoshaItem {
  name: string;
  present: boolean;
  condition: string;
  summary: string;
}

export interface ChartResponse {
  chart: ChartData;
  doshas: DoshaItem[];
  transitions: {
    current_mahadasha: string | null;
    current_antardasha: string | null;
    changes_next_12m: { level: string; lord: string; parent_lord: string; starts_on: string }[];
  };
}

export interface ChatSentence {
  text: string;
  rule_ids: string[];
}

export interface MatchedRule {
  rule_id: string;
  topic: string;
  condition: string;
  interpretation: string;
  reference?: string;
  source_title?: string;
  source_locator?: string;
}

export interface ChatSource {
  id: string;
  source_title: string;
  source_locator?: string;
  source_author?: string;
  source_url?: string;
}

export interface Product {
  product_id: string;
  name: string;
  category: string;
  category_label?: string;
  price_inr: number;
  topics: string[];
  description: string;
  image_url: string;
}

export interface ChatReply {
  role: "assistant";
  content: string;
  sentences?: ChatSentence[];
  warnings?: string[];
  picked?: MatchedRule[];
  sources?: ChatSource[];
  related?: Product[];
  suggestions?: string[];
  is_referral?: boolean;
  latest_topics?: string[];
}

export interface TopicItem {
  id: string;
  label: string;
  icon: string;
  questions: string[];
}

export interface HoroscopeSign {
  sign: string;
  sign_label?: string;
  sanskrit: string;
  sanskrit_en: string;
  sanskrit_hi: string;
  transit_moon_sign: string;
  transit_moon_sign_label?: string;
  house_from_moon: number;
  rule_id: string;
  mood: string;
  outlook: string;
  bars: {
    love: number;
    career: number;
    money: number;
    energy: number;
  };
  lucky_number: number;
  lucky_colour: string;
  lucky_colour_hex: string;
}

export interface HoroscopeResponse {
  day: "today" | "tomorrow";
  date: string;
  city: string;
  transit_moon_sign: string;
  transit_moon_sign_label?: string;
  selected: HoroscopeSign;
  signs: HoroscopeSign[];
}

export interface PanchangResponse {
  date_local: string;
  city: string;
  vara: string;
  tithi: string;
  tithi_number: number;
  paksha: string;
  nakshatra: string;
  pada: number;
  nakshatra_end_local: string;
  yoga: string;
  karana: string;
  ritu: string;
  ayan: string;
  amanta_month: string;
  purnimanta_month: string;
  shaka_samvat: number;
  vikram_samvat: number;
  sun_longitude: number;
  moon_longitude: number;
  sunrise_local: string;
  sunset_local: string;
}

export interface MatchingResponse {
  partner_a: { name: string; lagna: string; moon_sign: string; nakshatra: string; pada: number };
  partner_b: { name: string; lagna: string; moon_sign: string; nakshatra: string; pada: number };
  kootas: { koota: string; partner_a: string; partner_b: string; score: number; max: number; note: string }[];
  total: number;
  max_total: number;
  reference: string;
}

export interface OrderRecord {
  id: string;
  reference?: string;
  items: { product_id?: string; name: string; qty: number; unit_price?: number; line_total?: number }[];
  total: number;
  name?: string;
  phone?: string;
  email?: string;
  address?: string;
  language?: Language;
  status: "new" | "confirmed" | "shipped" | "cancelled";
  created_at: string;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body && typeof body.detail === "string") {
        detail = body.detail;
      }
    } catch {
      // ignore non-json errors
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

function placeQueryParams(place?: string | PlaceSelection | BirthInput | null): string {
  if (!place) return "city=Delhi";
  if (typeof place === "string") return `city=${encodeURIComponent(place || "Delhi")}`;
  const sp = new URLSearchParams();
  if (place.place_id != null) {
    sp.set("place_id", String(place.place_id));
  }
  const label = "label" in place ? place.label : place.city;
  if (label) sp.set("label", label);
  if (place.lat != null && place.lon != null && place.tz) {
    sp.set("lat", String(place.lat));
    sp.set("lon", String(place.lon));
    sp.set("tz", place.tz);
  } else if (label && place.place_id == null) {
    sp.set("city", label);
  }
  return sp.toString();
}

export const api = {
  getStats: () => request<{ cities: number; places?: number; rules: number; topics: number; products: number }>("/api/stats"),
  getConfig: () => request<{ razorpay_enabled: boolean; razorpay_key_id: string | null; retention_days?: number }>("/api/config"),
  getPlaceCountries: () => request<PlaceCountry[]>("/api/places/countries"),
  getPlaceStates: (country = "IN") =>
    request<PlaceState[]>(`/api/places/states?country=${encodeURIComponent(country)}`),
  getPopularPlaces: (country?: string, limit?: number) => {
    const sp = new URLSearchParams();
    if (country) sp.set("country", country);
    if (limit != null) sp.set("limit", String(limit));
    const qs = sp.toString();
    return request<PlaceItem[]>(`/api/places/popular${qs ? `?${qs}` : ""}`);
  },
  searchPlaces: (params: {
    q: string;
    state?: string;
    country?: string;
    limit?: number;
    signal?: AbortSignal;
  }) => {
    const sp = new URLSearchParams({
      q: params.q,
      state: params.state ?? "",
      country: params.country ?? "IN",
      limit: String(params.limit ?? 15),
    });
    return request<PlaceItem[]>(`/api/places/search?${sp.toString()}`, { signal: params.signal });
  },
  getPlace: (placeId: number) => request<PlaceItem>(`/api/places/${placeId}`),
  getTopics: (lang: Language) => request<{ topics: TopicItem[] }>(`/api/topics?lang=${lang}`),
  calculateChart: (birth: BirthInput) =>
    request<ChartResponse>("/api/chart", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(birth),
    }),
  downloadChartPdf: async (birth: BirthInput): Promise<Blob> => {
    const res = await fetch("/api/chart/pdf", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(birth),
    });
    if (!res.ok) {
      throw new Error("Could not generate PDF report.");
    }
    return res.blob();
  },
  sendChat: (payload: {
    birth: BirthInput;
    message: string;
    history: { role: "user" | "assistant"; content: string }[];
    latest_topics: string[];
    lang: Language;
  }) =>
    request<ChatReply>("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  getHoroscope: (
    moonSign: string,
    day: "today" | "tomorrow",
    place: string | PlaceSelection | BirthInput | null | undefined,
    lang: Language
  ) =>
    request<HoroscopeResponse>(
      `/api/horoscope?moon_sign=${encodeURIComponent(moonSign)}&day=${day}&${placeQueryParams(place)}&lang=${lang}`
    ),
  getPanchang: (dateStr: string, place: string | PlaceSelection | BirthInput) =>
    request<PanchangResponse>(`/api/panchang?date=${encodeURIComponent(dateStr)}&${placeQueryParams(place)}`),
  calculateMatching: (partner_a: BirthInput, partner_b: BirthInput) =>
    request<MatchingResponse>("/api/matching", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ partner_a, partner_b }),
    }),
  getProducts: (lang: Language, category = "All") =>
    request<{ categories: string[]; category_labels?: Record<string, string>; products: Product[] }>(
      `/api/products?lang=${lang}&category=${encodeURIComponent(category)}`
    ),
  createOrder: (payload: {
    items: { product_id: string; qty: number }[];
    name: string;
    phone: string;
    email: string;
    address: string;
    language: Language;
  }) =>
    request<OrderRecord>("/api/orders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  getOrder: (orderId: string) => request<OrderRecord>(`/api/orders/${encodeURIComponent(orderId)}`),
  createRazorpayOrder: (payload: {
    items: { product_id: string; qty: number }[];
    name: string;
    phone: string;
    email: string;
    address: string;
    language: Language;
  }) =>
    request<{
      razorpay_order_id: string;
      amount: number;
      currency: string;
      key_id: string;
    }>("/api/payments/razorpay/order", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  verifyRazorpayPayment: (payload: {
    items: { product_id: string; qty: number }[];
    name: string;
    phone: string;
    email: string;
    address: string;
    language: Language;
    razorpay_order_id: string;
    razorpay_payment_id: string;
    razorpay_signature: string;
  }) =>
    request<OrderRecord>("/api/payments/razorpay/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  adminListOrders: (token: string) =>
    request<{ orders: OrderRecord[] }>("/api/admin/orders", {
      headers: { "X-Admin-Token": token },
    }),
  adminUpdateOrder: (token: string, orderId: string, status: OrderRecord["status"]) =>
    request<OrderRecord>(`/api/admin/orders/${encodeURIComponent(orderId)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", "X-Admin-Token": token },
      body: JSON.stringify({ status }),
    }),
};
