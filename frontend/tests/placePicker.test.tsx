// @vitest-environment jsdom
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { api, BirthInput, PlaceSelection } from "../src/api/client";
import { PlacePicker } from "../src/components/PlacePicker";
import { AppProvider } from "../src/context/AppContext";
import { migrateLegacyBirth } from "../src/utils/profileMigration";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.useRealTimers();
  localStorage.clear();
});

describe("migrateLegacyBirth", () => {
  it("resolves a legacy city-only profile once and attaches place_id + snapshot", async () => {
    const legacy: BirthInput = {
      name: "Kiran",
      birth_date: "1995-08-15",
      birth_time: "10:30:00",
      time_known: true,
      city: "Kakinada",
    };
    const searchMock = vi.fn(async () => [
      {
        id: 1268561,
        ascii_name: "Kakinada",
        name: "Kākināda",
        label: "Kakinada, Kakinada, Andhra Pradesh, India",
        district: "Kakinada",
        state: "Andhra Pradesh",
        country: "India",
        lat: 16.96036,
        lon: 82.23809,
        tz: "Asia/Kolkata",
      },
    ]);

    const res = await migrateLegacyBirth(legacy, searchMock);
    expect(searchMock).toHaveBeenCalledTimes(1);
    expect(res.migrated).toBe(true);
    expect(res.needsPlace).toBe(false);
    expect(res.birth?.place_id).toBe(1268561);
    expect(res.birth?.city).toBe("Kakinada, Kakinada, Andhra Pradesh, India");
    expect(res.birth?.tz).toBe("Asia/Kolkata");
  });

  it("flags needsPlace when legacy city search returns no match", async () => {
    const legacy: BirthInput = {
      name: "Asha",
      birth_date: "1995-08-15",
      birth_time: "10:30:00",
      time_known: true,
      city: "NonexistentTownXYZ",
    };
    const res = await migrateLegacyBirth(legacy, async () => []);
    expect(res.migrated).toBe(false);
    expect(res.needsPlace).toBe(true);
  });

  it("skips migration if profile already has place_id or snapshot", async () => {
    const modern: BirthInput = {
      name: "Asha",
      birth_date: "1995-08-15",
      birth_time: "10:30:00",
      time_known: true,
      city: "Kakinada, Kakinada, Andhra Pradesh, India",
      place_id: 1268561,
      lat: 16.96,
      lon: 82.23,
      tz: "Asia/Kolkata",
    };
    const searchMock = vi.fn(async () => []);
    const res = await migrateLegacyBirth(modern, searchMock);
    expect(searchMock).not.toHaveBeenCalled();
    expect(res.needsPlace).toBe(false);
  });
});

describe("PlacePicker component", () => {
  function setupMocks() {
    vi.spyOn(api, "getPlaceCountries").mockResolvedValue([
      { code: "IN", name: "India" },
      { code: "US", name: "United States" },
    ]);
    vi.spyOn(api, "getPlaceStates").mockResolvedValue([
      { code: "02", name: "Andhra Pradesh", type: "state" },
      { code: "07", name: "Delhi", type: "ut" },
    ]);
    vi.spyOn(api, "getPopularPlaces").mockResolvedValue([
      {
        id: 1273294,
        legacy_name: "Delhi",
        ascii_name: "Delhi",
        label: "Delhi, Delhi, India",
        lat: 28.65195,
        lon: 77.23149,
        tz: "Asia/Kolkata",
      },
    ]);
  }

  it("debounces search by 250ms, supports keyboard selection, Change button, empty state, and manual fallback", async () => {
    setupMocks();
    const searchSpy = vi.spyOn(api, "searchPlaces").mockImplementation(async ({ q }) => {
      if (q.toLowerCase().startsWith("zz")) return [];
      return [
        {
          id: 1268561,
          ascii_name: "Kakinada",
          label: "Kakinada, Kakinada, Andhra Pradesh, India",
          district: "Kakinada",
          state: "Andhra Pradesh",
          country: "India",
          lat: 16.96036,
          lon: 82.23809,
          tz: "Asia/Kolkata",
        },
      ];
    });

    vi.useFakeTimers();
    let currentValue: PlaceSelection | null = null;
    const handleChange = vi.fn((next: PlaceSelection | null) => {
      currentValue = next;
    });

    const { rerender } = render(
      <AppProvider>
        <PlacePicker id="test-picker" label="Place of birth" value={currentValue} onChange={handleChange} />
      </AppProvider>
    );

    const input = screen.getByRole("combobox", { name: "City, town or village" });
    expect(input.getAttribute("placeholder")).toBe("Search any city, town or village");

    fireEvent.change(input, { target: { value: "Kak" } });
    expect(searchSpy).not.toHaveBeenCalled();

    await act(async () => {
      await vi.advanceTimersByTimeAsync(260);
    });
    expect(searchSpy).toHaveBeenCalledTimes(1);
    const listbox = screen.getByRole("listbox");
    expect(listbox).toBeTruthy();
    expect(within(listbox).getByRole("option")).toBeTruthy();

    fireEvent.keyDown(input, { key: "Enter" });
    expect(handleChange).toHaveBeenCalledWith({
      place_id: 1268561,
      label: "Kakinada, Kakinada, Andhra Pradesh, India",
      lat: 16.96036,
      lon: 82.23809,
      tz: "Asia/Kolkata",
    });

    // Re-render with selected chip and verify Change clears it
    rerender(
      <AppProvider>
        <PlacePicker id="test-picker" label="Place of birth" value={currentValue} onChange={handleChange} />
      </AppProvider>
    );
    const changeBtn = screen.getByRole("button", { name: "Change" });
    fireEvent.click(changeBtn);
    expect(handleChange).toHaveBeenLastCalledWith(null);

    // Re-render cleared and test empty state + manual coordinate validation
    rerender(
      <AppProvider>
        <PlacePicker id="test-picker" label="Place of birth" value={null} onChange={handleChange} />
      </AppProvider>
    );
    fireEvent.change(screen.getByRole("combobox", { name: "City, town or village" }), { target: { value: "zzzz" } });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(260);
    });
    expect(screen.getByText("No match. Try a larger town nearby.")).toBeTruthy();

    const cantFindBtn = screen.getByRole("button", { name: "Can't find it?" });
    fireEvent.click(cantFindBtn);

    fireEvent.change(screen.getByLabelText("Latitude (-90 to 90)"), { target: { value: "200" } });
    fireEvent.change(screen.getByLabelText("Longitude (-180 to 180)"), { target: { value: "81.2" } });
    fireEvent.click(screen.getByRole("button", { name: "Use these coordinates" }));
    expect(screen.getByText("Enter a valid latitude between -90 and 90.")).toBeTruthy();

    fireEvent.change(screen.getByLabelText("Latitude (-90 to 90)"), { target: { value: "16.5" } });
    fireEvent.change(screen.getByLabelText("Place label (optional)"), { target: { value: "My Village" } });
    fireEvent.click(screen.getByRole("button", { name: "Use these coordinates" }));
    expect(handleChange).toHaveBeenLastCalledWith({
      place_id: null,
      label: "My Village",
      lat: 16.5,
      lon: 81.2,
      tz: "Asia/Kolkata",
    });
  });
});
