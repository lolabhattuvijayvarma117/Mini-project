import { defineConfig } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const venvPython = path.resolve(__dirname, "../.venv/bin/python");
const pythonBin = fs.existsSync(venvPython) ? venvPython : "python";
const backendDir = path.resolve(__dirname, "../backend");

process.env.NO_PROXY = "127.0.0.1,localhost";
process.env.no_proxy = "127.0.0.1,localhost";
delete process.env.HTTP_PROXY;
delete process.env.http_proxy;

export default defineConfig({
  testDir: "./e2e",
  timeout: 45_000,
  use: {
    baseURL: "http://127.0.0.1:8010",
    headless: true,
  },
  webServer: {
    command: `"${pythonBin}" -m uvicorn app.main:app --host 127.0.0.1 --port 8010`,
    cwd: backendDir,
    url: "http://127.0.0.1:8010/api/health",
    reuseExistingServer: false,
    env: {
      ...process.env,
      DATABASE_URL: "sqlite:///./e2e_orders.db",
      ADMIN_TOKEN: "e2e-admin-token",
    },
  },
});
