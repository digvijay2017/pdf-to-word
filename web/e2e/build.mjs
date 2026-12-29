// The finished website, calling the service at another address than its own.
import { execSync } from "node:child_process";

execSync("next build", { stdio: "inherit", env: { ...process.env, NEXT_PUBLIC_API_URL: "http://127.0.0.1:8201" } });
