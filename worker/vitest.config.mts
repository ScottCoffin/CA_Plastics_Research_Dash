import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";
import { cloudflareTest, readD1Migrations } from "@cloudflare/vitest-pool-workers";

// Tests run inside workerd with a local D1 (miniflare). Test-only bindings override the
// production defaults: outbox mail instead of Resend, and fake secrets.
export default defineConfig(async () => {
  const migrations = await readD1Migrations(fileURLToPath(new URL("./migrations", import.meta.url)));
  // ALERTS_DB is a separate database with its own folder, so `wrangler d1 migrations apply DB`
  // never touches the alerts tables.
  const alertsMigrations = await readD1Migrations(
    fileURLToPath(new URL("./migrations_alerts", import.meta.url)),
  );
  return {
    plugins: [
      cloudflareTest({
        wrangler: { configPath: "./wrangler.toml" },
        miniflare: {
          d1Databases: { ALERTS_DB: "alerts-test-db" },
          bindings: {
            TEST_MIGRATIONS: migrations,
            TEST_ALERTS_MIGRATIONS: alertsMigrations,
            ALERTS_OPEN: "true",
            ALERTS_UPLOAD_SECRET: "test-upload-secret-0123456789abcdef",
            ALERTS_HASH_KEY: "test-alerts-hash-key-0123456789abcdef",
            ALERTS_PILOT_KEY: "test-alerts-pilot-key-0123456789abcdef",
            RESEND_WEBHOOK_SECRET: "whsec_MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=",
            MAIL_MODE: "outbox",
            TURNSTILE_SECRET: "test-turnstile-secret",
            SESSION_SIGNING_KEY: "test-session-signing-key-0123456789abcdef",
            EMAIL_HASH_KEY: "test-email-hash-key-0123456789abcdef",
            ORCID_CLIENT_ID: "APP-TEST-0000000000",
            ORCID_CLIENT_SECRET: "test-orcid-client-secret",
          },
        },
      }),
    ],
    test: {
      include: ["test/**/*.test.ts"],
      setupFiles: ["./test/setup.ts"],
    },
  };
});
