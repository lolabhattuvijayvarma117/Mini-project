import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const tokensPath = path.resolve(__dirname, "../design_tokens.json");

function designTokensPlugin(): Plugin {
  const virtualId = "virtual:tokens.css";
  const resolvedId = "\0" + virtualId;
  return {
    name: "jyotishgpt-design-tokens",
    transformIndexHtml(html) {
      const t = JSON.parse(fs.readFileSync(tokensPath, "utf-8"));
      return {
        html,
        tags: [
          {
            tag: "meta",
            attrs: { name: "theme-color", content: t.primary },
            injectTo: "head",
          },
        ],
      };
    },
    resolveId(id) {
      if (id === virtualId) return resolvedId;
    },
    load(id) {
      if (id !== resolvedId) return;
      const t = JSON.parse(fs.readFileSync(tokensPath, "utf-8"));
      return `:root {
  --background-from: ${t.background_from};
  --background-to: ${t.background_to};
  --surface: ${t.surface};
  --primary: ${t.primary};
  --cta: ${t.cta};
  --accent: ${t.accent};
  --text: ${t.text};
  --text-muted: ${t.text_muted};
  --online: ${t.online};
  --border: ${t.border};
  --outline-green: ${t.outline_green};
  --bar-love: ${t.bar_love};
  --bar-career: ${t.bar_career};
  --bar-energy: ${t.bar_energy};
  --bar-money: ${t.bar_money};
  --font-heading: "${t.font_heading}";
  --font-body: "${t.font_body}";
  --font-hindi: "${t.font_hindi}";
  --radius-card: ${t.radius_card};
  --card-shadow: ${t.card_shadow};
}`;
    },
  };
}

export default defineConfig({
  plugins: [designTokensPlugin(), tailwindcss(), react()],
  server: {
    port: 5173,
    fs: {
      allow: [".."],
    },
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
});
