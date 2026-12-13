import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const localesDir = path.resolve(__dirname, "../src/locales");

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

const pattern = new RegExp(
  `\\b(?:${FORBIDDEN_WORDS.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})\\b`,
  "i"
);

function walkStrings(value, trail = "", out = []) {
  if (typeof value === "string") {
    out.push({ trail, value });
  } else if (Array.isArray(value)) {
    value.forEach((item, idx) => walkStrings(item, `${trail}[${idx}]`, out));
  } else if (value && typeof value === "object") {
    for (const [k, v] of Object.entries(value)) {
      walkStrings(v, trail ? `${trail}.${k}` : k, out);
    }
  }
  return out;
}

const files = fs.readdirSync(localesDir).filter((f) => f.endsWith(".json"));
if (files.length === 0) {
  console.error("No locale JSON files found.");
  process.exit(1);
}

const violations = [];
for (const file of files) {
  const full = path.join(localesDir, file);
  const data = JSON.parse(fs.readFileSync(full, "utf-8"));
  for (const { trail, value } of walkStrings(data)) {
    const match = value.match(pattern);
    if (match) {
      violations.push(`${file}:${trail} matched forbidden term "${match[0]}" in: ${value}`);
    }
  }
}

if (violations.length > 0) {
  console.error("Forbidden words found in locale files:\n" + violations.join("\n"));
  process.exit(1);
}

console.log(`Locale scan passed (${files.length} files checked, 0 forbidden terms).`);
