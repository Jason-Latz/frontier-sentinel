import { BASE_URL } from "../playwright.config";
import { writeHeaders } from "./helpers";

export default async function teardown() {
  if (process.env.E2E_SKIP_RESET) return;
  const res = await fetch(BASE_URL + "/reset", { method: "POST", headers: writeHeaders });
  console.log(`POST /reset -> ${res.status}`);
}
