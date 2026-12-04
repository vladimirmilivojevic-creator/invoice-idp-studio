import { defineConfig, devices } from "@playwright/test";

// End-to-end tests start the real FastAPI backend on a fresh SQLite database and the built Next.js app.
// PYTHON points to the backend virtualenv, e.g. ..\backend\.venv\Scripts\python.exe on Windows.
const python = process.env.PYTHON ?? "python";

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  retries: process.env.CI ? 1 : 0,
  workers: 1, // one SQLite database shared by all tests
  reporter: process.env.CI ? [["github"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: "http://localhost:3000",
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: `${python} -m app.seed --reset && ${python} -m uvicorn app.main:app --port 8000`,
      cwd: "../backend",
      url: "http://localhost:8000/health",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
      env: {
        DATABASE_URL: "sqlite+aiosqlite:///./e2e.db",
        BCRYPT_ROUNDS: "4",
        GEMINI_API_KEY: "", // never call a real model from tests
        OPENAI_API_KEY: "",
      },
    },
    {
      command: "npm run start",
      url: "http://localhost:3000",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
  ],
});
