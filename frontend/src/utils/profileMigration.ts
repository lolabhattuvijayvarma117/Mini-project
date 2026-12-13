import { api, BirthInput, PlaceItem } from "../api/client";

export interface MigrationResult {
  birth: BirthInput | null;
  needsPlace: boolean;
  migrated: boolean;
}

export function pickBestPlaceMatch(query: string, candidates: PlaceItem[]): PlaceItem | null {
  if (!candidates || candidates.length === 0) return null;
  const q = query.trim().toLowerCase();
  const exact = candidates.find(
    (c) =>
      c.ascii_name?.toLowerCase() === q ||
      c.name?.toLowerCase() === q ||
      c.legacy_name?.toLowerCase() === q
  );
  return exact || candidates[0];
}

export async function migrateLegacyBirth(
  saved: BirthInput | null,
  searchFn: (q: string) => Promise<PlaceItem[]> = (q) =>
    api.searchPlaces({ q, country: "ALL", limit: 5 })
): Promise<MigrationResult> {
  if (!saved) {
    return { birth: null, needsPlace: false, migrated: false };
  }
  const hasPlaceId = saved.place_id !== undefined && saved.place_id !== null;
  const hasCoords = saved.lat !== undefined && saved.lon !== undefined && Boolean(saved.tz);
  if (hasPlaceId || hasCoords) {
    return { birth: saved, needsPlace: false, migrated: false };
  }

  const query = (saved.city || "").trim();
  if (query.length < 2) {
    return { birth: saved, needsPlace: true, migrated: false };
  }

  try {
    const matches = await searchFn(query);
    const chosen = pickBestPlaceMatch(query, matches);
    if (!chosen) {
      return { birth: saved, needsPlace: true, migrated: false };
    }
    return {
      birth: {
        ...saved,
        place_id: chosen.id,
        city: chosen.label,
        lat: chosen.lat,
        lon: chosen.lon,
        tz: chosen.tz,
      },
      needsPlace: false,
      migrated: true,
    };
  } catch {
    return { birth: saved, needsPlace: true, migrated: false };
  }
}
