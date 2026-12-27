// specone prompt-suggestion mod (NEXT-SUGGEST-AC05): when a main-loop reply
// ends with `Next: `<command>``, offer that command as the prompt suggestion.
// Uses only the Claude Code mods API: no import, no package.

// The last non-empty line is `Next: ` and one code span (same source in Python re).
const NEXT_LINE = /(?:^|\n)Next: `([^`\n]+)`\s*$/;

// Only a known form is offered: a specone skill or CLI command, or the
// security skill's commit command; no shell tail (same source in Python re).
// CLI arguments may be quoted ('...' or "..." with no $, backtick, \ or !);
// `<`, `>`, `|`, `&`, `;` and `$` stay out, so a `<placeholder>` template is
// not a runnable command and gets no suggestion.
const KNOWN_FORM = /^(?:\/specone:[a-z][a-z0-9-]*(?: [^`\r\n]+)?|\$specone-[a-z][a-z0-9-]*(?: [^`\r\n]+)?|! (?:\.specone\/bin\/)?specone(?: (?:[A-Za-z0-9_.,:=@\/-]|'[^'\r\n]*'|"[^"$`\\!\r\n]*")+)+|! git add -u(?: && git add (?:\.\/)?\.{0,2}[A-Za-z0-9_,:=@][A-Za-z0-9_.,:=@-]*(?:\/\.{0,2}[A-Za-z0-9_,:=@][A-Za-z0-9_.,:=@-]*)*(?: (?:\.\/)?\.{0,2}[A-Za-z0-9_,:=@][A-Za-z0-9_.,:=@-]*(?:\/\.{0,2}[A-Za-z0-9_,:=@][A-Za-z0-9_.,:=@-]*)*)*)? && git commit -m "fix: security fixes [0-9]{8}")$/;

let pending = null;

async function suggestionsOff($) {
  const env = await $.env.get("CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION");
  if (env !== undefined) return env === "false" || env === "0";
  const settings = await $.settings.read();
  return Boolean(settings) && settings.promptSuggestionEnabled === false;
}

async function onTurnComplete($, e) {
  pending = null;
  if (e.reason !== "answer" || e.isAborted) return;
  const surfaces = await $.session.surfaces();
  if (!surfaces.includes("terminal")) return;
  if (await suggestionsOff($)) return;
  const match = NEXT_LINE.exec(e.answer || "");
  if (!match || !KNOWN_FORM.test(match[1])) return;
  pending = match[1];
}

export function register(on) {
  on("turn.complete", async ($, e, next) => {
    if (e.agentId !== undefined) return next(e);
    try {
      await onTurnComplete($, e);
    } catch {
      pending = null;
    }
    const result = await next(e);
    try {
      if (pending !== null) void $.prompt.suggest({ text: pending }).catch(() => {});
    } catch {
      // the suggestion is optional; the turn already passed on unchanged
    }
    return result;
  });

  on("prompt.suggest", async ($, e, next) => {
    let text = null;
    try {
      const known = pending !== null && KNOWN_FORM.test(pending);
      if (known && e.origin && e.origin.kind === "suggestion") text = pending;
    } catch {
      text = null;
    }
    return text === null ? next(e) : next({ ...e, text });
  });
}
