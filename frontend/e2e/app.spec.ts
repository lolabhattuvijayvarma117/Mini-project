import { expect, test } from "@playwright/test";

const FORBIDDEN_WORDS = [
  "demo",
  "mock",
  "lorem",
  "offline",
  "template",
  "streamlit",
  "claude",
  "anthropic",
  "api key",
  "not connected",
  "coming soon",
  "google gemini",
  "gemini-pro",
  "gemini-flash",
  "groq",
  "openrouter",
  "ollama",
  "openai",
  "gpt-4",
  "gpt-3",
  "llama",
  "mixtral",
  "qwen",
  "deepseek",
];

const FORBIDDEN_RE = new RegExp(
  `\\b(?:${FORBIDDEN_WORDS.map((w) => w.replace(/[.*+?^${}()|[\\]\\\\]/g, "\\$&")).join("|")})\\b`,
  "i"
);

const ALL_ROUTES = [
  "/",
  "/chat",
  "/horoscope",
  "/panchang",
  "/kundli",
  "/matching",
  "/dasha",
  "/shop",
  "/profile",
  "/privacy",
  "/terms",
  "/admin",
  "/missing-page-404",
];

async function assertNoForbiddenWords(page: import("@playwright/test").Page, route: string, lang: string) {
  const text = await page.evaluate(() => document.body.innerText);
  const match = text.match(FORBIDDEN_RE);
  expect(match, `Forbidden word "${match?.[0]}" found on ${route} (${lang})`).toBeNull();
}

async function completeOnboardingWithStateAndSearch(page: import("@playwright/test").Page) {
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByLabel("Name or alias").fill("Asha");
  await page.getByRole("button", { name: "Continue" }).click();

  // Step 3: "Build my chart" must start disabled until a place is selected
  const finishBtn = page.getByRole("button", { name: "Build my chart" });
  await expect(finishBtn).toBeDisabled();

  // Pick state "Andhra Pradesh" ("02"), type "Kak", select Kakinada
  const stateSelect = page.getByLabel("State or UT");
  await expect(stateSelect.locator('option[value="02"]')).toBeAttached();
  await stateSelect.selectOption("02");

  const combobox = page.getByRole("combobox", { name: "City, town or village" });
  await combobox.fill("Kak");
  const kakOption = page.getByRole("listbox").getByRole("option", { name: /Kakinada/i }).first();
  await expect(kakOption).toBeVisible();
  await kakOption.click();

  await expect(page.getByText(/Kakinada, Kakinada, Andhra Pradesh, India/)).toBeVisible();
  await expect(finishBtn).toBeEnabled();
  await finishBtn.click();
  await expect(page.getByRole("dialog")).toBeHidden();
}

test("onboarding with state filter and type-ahead, attribution, every route EN & HI, and core flows work", async ({ page }) => {
  const pageErrors: string[] = [];
  page.on("pageerror", (err) => pageErrors.push(err.message));

  await page.goto("/");
  await completeOnboardingWithStateAndSearch(page);

  // Home stats & GeoNames attribution
  await expect(page.getByText("Place data from GeoNames (geonames.org), licensed CC BY 4.0.")).toBeVisible();
  const kpiText = await page.locator(".kpi-card .kpi-value").first().innerText();
  expect(kpiText.trim()).not.toBe("145");

  // Check every route in English
  for (const route of ALL_ROUTES) {
    await page.goto(route);
    await page.waitForLoadState("networkidle");
    await assertNoForbiddenWords(page, route, "en");
  }

  // Switch to Hindi and check every route
  await page.goto("/");
  await page.getByRole("button", { name: "हिं" }).click();
  for (const route of ALL_ROUTES) {
    await page.goto(route);
    await page.waitForLoadState("networkidle");
    await assertNoForbiddenWords(page, route, "hi");
  }

  // Switch back to English for functional checks
  await page.getByRole("button", { name: "EN" }).click();

  // Privacy page attribution check
  await page.goto("/privacy");
  await expect(page.getByText(/Place data from GeoNames \(geonames\.org\), licensed CC BY 4\.0\./).first()).toBeVisible();

  // Chat: topic chip + Based on your chart chips + copy + referral gate + right time
  await page.goto("/chat");
  await page.getByRole("button", { name: "Will my career be stable?" }).click();
  await expect(page.getByText("Based on your chart").first()).toBeVisible();
  await expect(page.getByRole("button", { name: "Copy" }).first()).toBeVisible();
  await page.getByPlaceholder(/Ask about your career/i).fill("Is this the right time to switch jobs?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText(/Mahadasha/i).first()).toBeVisible();

  await page.getByPlaceholder(/Ask about your career/i).fill("Should I invest in stocks?");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByText(/qualified professional/i)).toBeVisible();

  // Horoscope: 12 Raashis, Tomorrow tab, T## chip, 4 bars (no Health)
  await page.goto("/horoscope");
  await expect(page.getByText(/T0\d|T1[0-2]/).first()).toBeVisible();
  await page.getByRole("tab", { name: "Tomorrow" }).click();
  await expect(page.getByText("Love")).toBeVisible();
  await expect(page.getByText("Career")).toBeVisible();
  await expect(page.getByText("Money")).toBeVisible();
  await expect(page.getByText("Energy")).toBeVisible();
  await expect(page.getByText("Health")).toHaveCount(0);

  // Kundli: Wheel & North Indian SVG
  await page.goto("/kundli");
  await expect(page.getByRole("img", { name: "Sidereal zodiac wheel" })).toBeVisible();
  await page.getByRole("button", { name: "North Indian (Diamond)" }).click();
  await expect(page.getByRole("img", { name: "North Indian diamond chart" })).toBeVisible();

  // Panchang
  await page.goto("/panchang");
  await expect(page.getByText("Shaka Samvat")).toBeVisible();
  await expect(page.getByText("Vikram Samvat")).toBeVisible();

  // Matching
  await page.goto("/matching");
  await page.getByRole("button", { name: "Calculate Match" }).click();
  await expect(page.getByText(/\/ 36/)).toBeVisible();

  // Shop + Order placement
  await page.goto("/shop");
  await page.getByRole("button", { name: "Add to cart" }).first().click();
  await page.getByLabel("Full name").fill("Asha Rao");
  await page.getByLabel("Phone number").fill("+91 9876543210");
  await page.getByLabel("Email address").fill("asha@example.com");
  await page.getByLabel("Delivery address").fill("12 MG Road, Bengaluru 560001");
  await page.getByRole("button", { name: "Place order" }).click();
  await expect(page).toHaveURL(/\/order\/JY-/);
  await expect(page.getByText("Order Confirmed")).toBeVisible();

  // Profile: Delete my data
  await page.goto("/profile");
  await page.getByRole("button", { name: "Delete my data" }).click();
  await expect(page.getByText(/have been cleared/i)).toBeVisible();

  expect(pageErrors).toEqual([]);
});

test("onboarding with state & type-ahead and layout overflow + #F6D424 at 390px and 1280px", async ({ page }) => {
  const routes = ["/", "/chat", "/horoscope", "/panchang", "/kundli", "/matching", "/dasha", "/shop", "/profile"];

  for (const width of [390, 1280]) {
    await page.setViewportSize({ width, height: 844 });
    await page.goto("/");
    await page.evaluate(() => localStorage.clear());
    await page.reload();

    await completeOnboardingWithStateAndSearch(page);

    for (const route of routes) {
      await page.goto(route);
      await page.waitForLoadState("networkidle");

      const overflow = await page.evaluate(
        () => document.documentElement.scrollWidth > document.documentElement.clientWidth
      );
      expect(overflow, `Horizontal overflow detected on ${route} at ${width}px`).toBe(false);

      const primaryBg = await page.evaluate(() => {
        const btn = document.querySelector(".btn-primary");
        return btn ? getComputedStyle(btn).backgroundColor : null;
      });
      if (primaryBg !== null) {
        expect(primaryBg, `Unexpected primary button color on ${route} at ${width}px`).toBe("rgb(246, 212, 36)");
      }
    }
  }
});
