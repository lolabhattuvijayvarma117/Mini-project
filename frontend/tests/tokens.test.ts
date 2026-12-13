import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const tokensPath = path.resolve(__dirname, "../../design_tokens.json");

describe("design_tokens.json", () => {
  it("contains the exact required token values and drops removed tokens", () => {
    const raw = JSON.parse(fs.readFileSync(tokensPath, "utf-8"));
    expect(raw).toEqual({
      background_from: "#FFFDF5",
      background_to: "#FEFCE8",
      surface: "#FFFFFF",
      primary: "#F6D424",
      cta: "#F6D424",
      accent: "#EAB308",
      text: "#1F2421",
      text_muted: "#6B7280",
      online: "#22C55E",
      border: "#ECE6D0",
      outline_green: "#A9D8B8",
      bar_love: "#E27A7A",
      bar_career: "#F4D77A",
      bar_energy: "#8FD19E",
      bar_money: "#E8A25A",
      font_heading: "Poppins",
      font_body: "Poppins",
      font_hindi: "Noto Sans Devanagari",
      radius_card: "24px",
      card_shadow: "0 4px 20px rgba(31,36,33,0.08)",
    });

    for (const removed of ["cta_soft", "bronze", "selected_from", "selected_to"]) {
      expect(raw).not.toHaveProperty(removed);
    }
  });
});
