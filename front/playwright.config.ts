import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
const url = "http://127.0.0.1:15173";
export default {
  use: { channel: "chrome", baseURL: url },
  webServer: [
    {
      command: "cd ../services/api-gateway && python3 run.py",
      port: 18080,
      env: {
        API_PORT: "18080",
        API_HOST: "127.0.0.1",
        REL_DB_DRIVER: "sqlite",
        SQLITE_PATH: join(mkdtempSync(join(tmpdir(), "echo-")), "test.db"),
      },
    },
    {
      command: "npm run dev -- --host 127.0.0.1 --port 15173 --strictPort",
      url,
      env: { ECHO_TEST: "1", ECHO_GATEWAY: "http://127.0.0.1:18080" },
    },
  ],
};
