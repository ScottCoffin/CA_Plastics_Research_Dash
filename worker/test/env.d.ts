import type { D1Migration } from "@cloudflare/vitest-pool-workers";
import type { Env } from "../src/env";

// Types the `env` exported by cloudflare:test (it reads the global Cloudflare.Env).
declare global {
  namespace Cloudflare {
    interface Env extends Omit<import("../src/env").Env, "DB" | "ALERTS_DB"> {
      DB: D1Database;
      ALERTS_DB: D1Database;
      TEST_ALERTS_MIGRATIONS: D1Migration[];
      TEST_MIGRATIONS: D1Migration[];
    }
  }
}

export type { Env };
