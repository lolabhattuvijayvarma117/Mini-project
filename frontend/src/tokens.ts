import rawTokens from "../../design_tokens.json";

export interface DesignTokens {
  background_from: string;
  background_to: string;
  surface: string;
  primary: string;
  cta: string;
  accent: string;
  text: string;
  text_muted: string;
  online: string;
  border: string;
  outline_green: string;
  bar_love: string;
  bar_career: string;
  bar_energy: string;
  bar_money: string;
  // Estimated by eye; change font_heading/font_body here if a measured font is adopted.
  font_heading: string;
  font_body: string;
  font_hindi: string;
  radius_card: string;
  card_shadow: string;
}

export const tokens: DesignTokens = rawTokens;

export function applyDesignTokens(root: HTMLElement = document.documentElement): void {
  const vars: Record<string, string> = {
    "--background-from": tokens.background_from,
    "--background-to": tokens.background_to,
    "--surface": tokens.surface,
    "--primary": tokens.primary,
    "--cta": tokens.cta,
    "--accent": tokens.accent,
    "--text": tokens.text,
    "--text-muted": tokens.text_muted,
    "--online": tokens.online,
    "--border": tokens.border,
    "--outline-green": tokens.outline_green,
    "--bar-love": tokens.bar_love,
    "--bar-career": tokens.bar_career,
    "--bar-energy": tokens.bar_energy,
    "--bar-money": tokens.bar_money,
    // Estimated by eye; change font_heading/font_body here if a measured font is adopted.
    "--font-heading": `"${tokens.font_heading}"`,
    "--font-body": `"${tokens.font_body}"`,
    "--font-hindi": `"${tokens.font_hindi}"`,
    "--radius-card": tokens.radius_card,
    "--card-shadow": tokens.card_shadow,
  };
  for (const [key, val] of Object.entries(vars)) {
    root.style.setProperty(key, val);
  }
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) {
    meta.setAttribute("content", tokens.primary);
  }
}
