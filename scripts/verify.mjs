// Usage: node scripts/verify.mjs [--skip-build]
// Runs lint, typecheck, build, a tracked-file secret scan, and prints a short summary.
// Never prints env values. Writes verify-report.txt (add it to .gitignore).
import { spawnSync } from "node:child_process";
import { readFileSync, writeFileSync, statSync } from "node:fs";

const skipBuild = process.argv.includes("--skip-build");
const results = [];
const tail = (s, n = 15) => s.trim().split(/\r?\n/).slice(-n).join("\n");

function run(name, cmd) {
  const r = spawnSync(cmd, { shell: true, encoding: "utf8" });
  const out = (r.stdout || "") + (r.stderr || "");
  const ok = r.status === 0;
  results.push({ name, ok, detail: ok ? "" : tail(out) });
}

run("lint", "npm run lint");
run("typecheck", "npx tsc --noEmit");
if (skipBuild) results.push({ name: "build", ok: true, detail: "SKIPPED (--skip-build)" });
else run("build", "npm run build");

// Secret scan over tracked files only
const tracked = spawnSync("git ls-files", { shell: true, encoding: "utf8" }).stdout.split(/\r?\n/).filter(Boolean);
const bad = [];
if (tracked.some((f) => /(^|\/)\.env(\..+)?$/.test(f) && !f.endsWith(".env.example"))) bad.push("an .env file is tracked by git");
const patterns = [/sb_secret_[A-Za-z0-9_-]{16,}/, /eyJ[A-Za-z0-9_-]{30,}\.[A-Za-z0-9_-]{30,}\.[A-Za-z0-9_-]{20,}/];
for (const f of tracked) {
  if (f.endsWith("package-lock.json")) continue;
  try {
    if (statSync(f).size > 1_000_000) continue;
    const text = readFileSync(f, "utf8");
    if (patterns.some((p) => p.test(text))) bad.push(`key-like string in ${f}`);
  } catch {}
}
results.push({ name: "secret-scan", ok: bad.length === 0, detail: bad.join("\n") });

const status = spawnSync("git status --short", { shell: true, encoding: "utf8" }).stdout.trim();
let report = results.map((r) => `${r.ok ? "PASS" : "FAIL"}  ${r.name}${r.detail ? "\n" + r.detail : ""}`).join("\n");
report += `\n\ngit status --short:\n${status || "(clean)"}\n`;
console.log(report);
writeFileSync("verify-report.txt", report);
process.exit(results.every((r) => r.ok) ? 0 : 1);
