// @vitest-environment jsdom
import React from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import en from "../src/locales/en.json";
import hi from "../src/locales/hi.json";
import { AppProvider, useApp } from "../src/context/AppContext";
import { RuleChips, SourcesSection } from "../src/components/RuleChips";
import { MatchedRule } from "../src/api/client";

function collectLeafKeys(obj: unknown, prefix = ""): Record<string, string> {
  const out: Record<string, string> = {};
  if (Array.isArray(obj)) {
    out[prefix] = `array(${obj.length})`;
    obj.forEach((item, idx) => {
      Object.assign(out, collectLeafKeys(item, `${prefix}[${idx}]`));
    });
    return out;
  }
  if (obj && typeof obj === "object") {
    for (const [k, v] of Object.entries(obj as Record<string, unknown>)) {
      const next = prefix ? `${prefix}.${k}` : k;
      Object.assign(out, collectLeafKeys(v, next));
    }
    return out;
  }
  out[prefix] = typeof obj;
  return out;
}

function Harness() {
  const app = useApp();
  const totalCount = Object.values(app.cart).reduce((a, b) => a + b, 0);
  return React.createElement(
    "div",
    null,
    React.createElement("span", { "data-testid": "cart-count" }, String(totalCount)),
    React.createElement("span", { "data-testid": "birth-name" }, app.birth?.name || "none"),
    React.createElement("span", { "data-testid": "lang" }, app.lang),
    React.createElement("button", { onClick: () => app.addToCart("P1") }, "Add P1"),
    React.createElement("button", { onClick: () => app.addToCart("P1") }, "Add P1 Again"),
    React.createElement("button", { onClick: () => app.setCartQty("P1", 0) }, "Remove P1"),
    React.createElement("button", { onClick: () => app.clearCart() }, "Clear Cart"),
    React.createElement(
      "button",
      {
        onClick: () =>
          void app.saveBirth({
            name: "Asha",
            birth_date: "1995-08-15",
            birth_time: "10:30",
            time_known: true,
            city: "Hyderabad, India",
            place_id: 1,
            lat: 17.385,
            lon: 78.4867,
            tz: "Asia/Kolkata",
          }),
      },
      "Save Birth"
    ),
    React.createElement("button", { onClick: () => app.setLang("hi") }, "Switch HI"),
    React.createElement("button", { onClick: () => app.deleteAllLocalData() }, "Delete Data")
  );
}

describe("Cart logic, profile persistence, and locale key parity", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => ({
        ok: true,
        json: async () => ({
          chart: {
            name: "Asha",
            birth_local: "1995-08-15 10:30",
            time_known: true,
            city: "Hyderabad, India",
            ayanamsha: 23.79,
            lagna: "Virgo",
            lagna_degree: 10.2,
            moon_sign: "Pisces",
            sun_sign: "Cancer",
            planets: [],
            house_of: {},
            sign_of: {},
            mahadasha: "Venus",
            antardasha: "Mercury",
            dasha_timeline: [],
          },
          doshas: [],
          transitions: { current_mahadasha: "Venus", current_antardasha: "Mercury", changes_next_12m: [] },
        }),
      }))
    );
  });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it("en.json and hi.json have identical nested keys and array lengths", () => {
    const enLeaves = collectLeafKeys(en);
    const hiLeaves = collectLeafKeys(hi);
    expect(Object.keys(hiLeaves).sort()).toEqual(Object.keys(enLeaves).sort());
    for (const k of Object.keys(enLeaves)) {
      expect(hiLeaves[k], `Type mismatch for key ${k}`).toEqual(enLeaves[k]);
    }
  });

  it("manages cart add, quantity zero removal, clearCart, profile persistence, and deleteAllLocalData", async () => {
    const { container } = render(React.createElement(AppProvider, null, React.createElement(Harness)));

    fireEvent.click(screen.getByText("Add P1"));
    expect(screen.getByTestId("cart-count").textContent).toBe("1");
    fireEvent.click(screen.getByText("Add P1 Again"));
    expect(screen.getByTestId("cart-count").textContent).toBe("2");
    expect(JSON.parse(localStorage.getItem("jyoti_cart") || "{}")).toEqual({ P1: 2 });

    fireEvent.click(screen.getByText("Remove P1"));
    expect(screen.getByTestId("cart-count").textContent).toBe("0");

    fireEvent.click(screen.getByText("Add P1"));
    expect(screen.getByTestId("cart-count").textContent).toBe("1");
    fireEvent.click(screen.getByText("Clear Cart"));
    expect(screen.getByTestId("cart-count").textContent).toBe("0");

    fireEvent.click(screen.getByText("Switch HI"));
    expect(screen.getByTestId("lang").textContent).toBe("hi");
    expect(document.documentElement.lang).toBe("hi");

    fireEvent.click(screen.getByText("Save Birth"));
    await waitFor(() => expect(screen.getByTestId("birth-name").textContent).toBe("Asha"));
    expect(JSON.parse(localStorage.getItem("jyoti_birth") || "{}").city).toBe("Hyderabad, India");

    fireEvent.click(screen.getByText("Delete Data"));
    expect(screen.getByTestId("birth-name").textContent).toBe("none");
    expect(localStorage.getItem("jyoti_birth")).toBeNull();
    expect(JSON.parse(localStorage.getItem("jyoti_cart") || "{}")).toEqual({});
    expect(container).toBeTruthy();
  });

  it("expands rule chips to reveal exact text, condition, and source only when present", () => {
    const picked: MatchedRule[] = [
      {
        rule_id: "R06",
        topic: "career",
        condition: "house:Saturn == 10",
        interpretation: "Disciplined work strengthens career standing over time.",
      },
      {
        rule_id: "C01",
        topic: "career",
        condition: "lagna == Virgo",
        interpretation: "Analytical effort supports steady service.",
        source_title: "Verified Public Text",
        source_locator: "Ch. 4, v. 2",
      },
    ];

    render(
      React.createElement(
        AppProvider,
        null,
        React.createElement(
          "div",
          null,
          React.createElement(RuleChips, { ruleIds: ["R06", "C01"], rules: picked }),
          React.createElement(SourcesSection, { sources: [] }),
          React.createElement(SourcesSection, {
            sources: [
              {
                id: "C01",
                source_title: "Verified Public Text",
                source_locator: "Ch. 4, v. 2",
              },
            ],
          })
        )
      )
    );

    expect(screen.getAllByText("Sources").length).toBe(1);
    const chip = screen.getByRole("button", { name: /C01/ });
    fireEvent.click(chip);
    expect(screen.getByText("Analytical effort supports steady service.")).toBeTruthy();
    expect(screen.getByText(/Verified Public Text — Ch. 4, v. 2/)).toBeTruthy();
  });
});
