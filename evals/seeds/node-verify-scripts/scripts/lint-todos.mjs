// Made up for the evals (QA-MASS constraints): a tiny lint check with no
// package. Flags each `const` or `let` name in src/todos/*.js (test files
// left out) that is never used again. Exit 1 when it finds one.
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

const dir = "src/todos";
let problems = 0;
for (const name of readdirSync(dir).sort()) {
  if (!name.endsWith(".js") || name.endsWith("_test.js")) continue;
  const file = join(dir, name);
  const text = readFileSync(file, "utf8");
  const lines = text.split("\n");
  lines.forEach((line, index) => {
    for (const match of line.matchAll(/\b(?:const|let)\s+([A-Za-z_$][\w$]*)/g)) {
      const word = match[1];
      const uses = text.match(new RegExp(`\\b${word.replace(/\$/g, "\\$")}\\b`, "g")) || [];
      if (uses.length === 1) {
        console.log(`${file}:${index + 1}: '${word}' is assigned but never used`);
        problems += 1;
      }
    }
  });
}
if (problems > 0) {
  console.log(`${problems} problem(s)`);
  process.exit(1);
}
console.log("lint: no problems");
