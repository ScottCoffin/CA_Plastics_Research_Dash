import {createHmac} from "node:crypto";

const key = process.env.ALERTS_PILOT_KEY;
if (!key || process.stdin.isTTY) {
  console.error("Set ALERTS_PILOT_KEY and supply one address on stdin.");
  process.exit(1);
}

process.stdin.setEncoding("utf8");
let input = "";
for await (const chunk of process.stdin) input += chunk;
const email = input.trim().toLowerCase();
if (email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
  console.error("Supply one valid email address.");
  process.exit(1);
}
console.log(createHmac("sha256", key).update(email, "utf8").digest("hex"));
