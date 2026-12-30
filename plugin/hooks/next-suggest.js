// specone prompt-suggestion mod (NEXT-SUGGEST-AC05, OWNER-INPUT-AC03): when a
// main-loop reply ends with `Next: `<text>``, offer that text as the prompt
// suggestion: an answer or template as it is, a command only in a known form.
// Uses only the Claude Code mods API: no import, no package.

// The last non-empty line is `Next: ` and one code span (same source in Python re).
const NEXT_LINE = /(?:^|\n)Next: `([^`\n]+)`\s*$/;

// The raw span: not empty, no leading whitespace, no control character or
// line break anywhere; a template's trailing space is kept (same source in
// Python re).
const SAFE_SPAN = /^[^\s\x00-\x1f\x7f-\x9f\ufeff][^\x00-\x1f\x7f-\x9f\u2028\u2029\ufeff]*$/;

// No `<` or `>` outside quotes, in every branch: a quote opens only when it
// closes later, so an unclosed quote hides nothing (same source in Python re).
const ANGLE_FREE = /^(?:[^<>'"]|'[^']*'|"[^"]*"|'(?=[^']*$)|"(?=[^"]*$))*$/;

// A span starting with `!` or `/` is offered only in a known form: a
// `/specone:<name>` skill command with optional arguments (a template's
// trailing space too), a specone CLI command, or the security skill's commit
// command; no shell tail (same source in Python re). CLI arguments may be
// quoted ('...' or "..." with no $, backtick, \ or !); `<`, `>`, `|`, `&`,
// `;` and `$` stay out, so a `<placeholder>` template gets no suggestion.
const KNOWN_FORM = /^(?:\/specone:[a-z][a-z0-9-]*(?: [^`\r\n]*)?|\$specone-[a-z][a-z0-9-]*(?: [^`\r\n]*)?|! (?:\.specone\/bin\/)?specone(?: (?:[A-Za-z0-9_.,:=@\/-]|'[^'\r\n]*'|"[^"$`\\!\r\n]*")+)+|! git add -u(?: && git add (?:\.\/)?\.{0,2}[A-Za-z0-9_,:=@][A-Za-z0-9_.,:=@-]*(?:\/\.{0,2}[A-Za-z0-9_,:=@][A-Za-z0-9_.,:=@-]*)*(?: (?:\.\/)?\.{0,2}[A-Za-z0-9_,:=@][A-Za-z0-9_.,:=@-]*(?:\/\.{0,2}[A-Za-z0-9_,:=@][A-Za-z0-9_.,:=@-]*)*)*)? && git commit -m "fix: security fixes [0-9]{8}")$/;

// The one predicate both callbacks use on the original span (OWNER-INPUT-AC03).
function offerable(text) {
  if (typeof text !== "string" || !SAFE_SPAN.test(text) || !ANGLE_FREE.test(text)) return false;
  if (text[0] === "!" || text[0] === "/") return KNOWN_FORM.test(text);
  return true;
}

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
  if (!match || !offerable(match[1])) return;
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
      const known = pending !== null && offerable(pending);
      if (known && e.origin && e.origin.kind === "suggestion") text = pending;
    } catch {
      text = null;
    }
    return text === null ? next(e) : next({ ...e, text });
  });
}
