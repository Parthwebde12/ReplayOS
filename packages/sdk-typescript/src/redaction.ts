/**
 * Best-effort client-side redaction engine for the ReplayOS TypeScript SDK.
 *
 * Mirrors `packages/core/redaction` rules so secrets are scrubbed with
 * `[REDACTED:<type>]` before leaving the host process. The collector remains
 * authoritative and runs redaction again before persistence.
 */

import type { Event, EventPayload } from "./types.js";

const REDACTED_MARKER_RE = /^\[REDACTED:[a-zA-Z0-9_-]+\]$/;

/** Raised when a user-defined redaction pattern or rule type is invalid. */
export class InvalidRedactionPatternError extends Error {
  constructor(message: string) {
    super(message);
    this.name = "InvalidRedactionPatternError";
  }
}

/** Format the canonical ReplayOS redaction placeholder. */
export function formatRedacted(ruleType: string): string {
  return `[REDACTED:${ruleType}]`;
}

/** Return true if value is already a ReplayOS redaction placeholder. */
export function isRedactedPlaceholder(value: string): boolean {
  return REDACTED_MARKER_RE.test(value.trim());
}

function shannonEntropy(value: string): number {
  if (!value) {
    return 0;
  }
  const counts = new Map<string, number>();
  for (const ch of value) {
    counts.set(ch, (counts.get(ch) ?? 0) + 1);
  }
  const length = value.length;
  let entropy = 0;
  for (const count of counts.values()) {
    const probability = count / length;
    entropy -= probability * Math.log2(probability);
  }
  return entropy;
}

/** Interface implemented by string-level redaction rules. */
export interface RedactionRule {
  readonly ruleType: string;
  redactString(value: string): { value: string; replacements: number };
}

function ensureGlobalIndicesRegex(pattern: RegExp): RegExp {
  let flags = pattern.flags;
  if (!flags.includes("g")) {
    flags += "g";
  }
  if (!flags.includes("d")) {
    flags += "d";
  }
  return new RegExp(pattern.source, flags);
}

/** Regex-based rule replacing matches (or a capture group) with `[REDACTED:<type>]`. */
export class RegexRedactionRule implements RedactionRule {
  readonly ruleType: string;
  readonly pattern: RegExp;
  readonly replaceGroup: number;

  constructor(ruleType: string, pattern: RegExp, replaceGroup = 0) {
    this.ruleType = ruleType;
    this.pattern = ensureGlobalIndicesRegex(pattern);
    this.replaceGroup = replaceGroup;
  }

  redactString(value: string): { value: string; replacements: number } {
    if (!value || isRedactedPlaceholder(value)) {
      return { value, replacements: 0 };
    }

    const placeholder = formatRedacted(this.ruleType);
    let replacements = 0;
    let output = "";
    let lastIndex = 0;

    this.pattern.lastIndex = 0;
    for (let match = this.pattern.exec(value); match !== null; match = this.pattern.exec(value)) {
      const fullMatch = match[0];
      const matchStart = match.index;
      const matchEnd = matchStart + fullMatch.length;

      // Guard against zero-length matches advancing infinitely.
      if (fullMatch.length === 0) {
        this.pattern.lastIndex = matchStart + 1;
        continue;
      }

      const target = match[this.replaceGroup];
      if (!target || isRedactedPlaceholder(target)) {
        output += value.slice(lastIndex, matchEnd);
        lastIndex = matchEnd;
        continue;
      }

      output += value.slice(lastIndex, matchStart);

      if (this.replaceGroup === 0) {
        output += placeholder;
      } else {
        const groupSpan = match.indices?.[this.replaceGroup];
        if (!groupSpan) {
          output += placeholder;
        } else {
          const [groupStart, groupEnd] = groupSpan;
          output +=
            fullMatch.slice(0, groupStart - matchStart) +
            placeholder +
            fullMatch.slice(groupEnd - matchStart);
        }
      }

      replacements += 1;
      lastIndex = matchEnd;
    }

    if (replacements === 0) {
      return { value, replacements: 0 };
    }

    output += value.slice(lastIndex);
    return { value: output, replacements };
  }
}

const INLINE_KEY_SECRET_RE = new RegExp(
  "\\b([a-z0-9_-]*(?:password|passwd|secret|api_key|apikey|access_token|" +
    "refresh_token|auth_token|private_key|client_secret|bearer_token)[a-z0-9_-]*)" +
    "(\\s*[:=]\\s*)(?:\"([^\\r\\n\"]{4,})\"|'([^\\r\\n']{4,})'|([^\\s,;\"']{4,}))",
  "gi",
);

/** Redacts inline `key=secret` / `key: secret` pairs for secret-like key names. */
export class InlineKeySecretRule implements RedactionRule {
  readonly ruleType = "secret_key";

  redactString(value: string): { value: string; replacements: number } {
    if (!value || isRedactedPlaceholder(value)) {
      return { value, replacements: 0 };
    }

    let replacements = 0;
    const placeholder = formatRedacted(this.ruleType);
    INLINE_KEY_SECRET_RE.lastIndex = 0;
    const redacted = value.replace(
      INLINE_KEY_SECRET_RE,
      (
        fullMatch: string,
        keyPart: string,
        separator: string,
        dqVal: string | undefined,
        sqVal: string | undefined,
        bareVal: string | undefined,
      ) => {
        const secretVal = dqVal ?? sqVal ?? bareVal ?? "";
        if (isRedactedPlaceholder(secretVal)) {
          return fullMatch;
        }
        replacements += 1;
        return `${keyPart}${separator}${placeholder}`;
      },
    );

    return { value: redacted, replacements };
  }
}

const AUTH_HEADER_KEYS = new Set(["authorization", "proxy_authorization"]);
const COOKIE_HEADER_KEYS = new Set(["cookie", "set_cookie", "cookies"]);
const EXACT_SECRET_KEYS = new Set([
  "password",
  "passwd",
  "secret",
  "token",
  "api_key",
  "apikey",
  "access_token",
  "refresh_token",
  "id_token",
  "auth_token",
  "bearer_token",
  "session_token",
  "client_secret",
  "private_key",
  "secret_key",
  "credential",
  "credentials",
  "x_api_key",
  "x_auth_token",
]);
const SECRET_KEY_SUFFIXES = [
  "_password",
  "_passwd",
  "_secret",
  "_api_key",
  "_apikey",
  "_access_token",
  "_refresh_token",
  "_id_token",
  "_auth_token",
  "_bearer_token",
  "_session_token",
  "_private_key",
  "_secret_key",
  "_credential",
  "_credentials",
];
const SECRET_HINT_PARTS = ["secret", "password", "passwd", "token", "key", "auth", "cred"];
const NON_SECRET_COUNT_KEYS = new Set([
  "token_count",
  "prompt_tokens",
  "completion_tokens",
  "total_tokens",
  "input_tokens",
  "output_tokens",
  "max_tokens",
  "tokenizer",
  "token_limit",
]);

function normalizeKey(key: string): string {
  return key
    .trim()
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
}

/** Return redaction rule type if an object key (and optional value) is sensitive. */
export function classifySecretKey(key: string, value: unknown = undefined): string | null {
  const normalized = normalizeKey(key);
  if (!normalized || NON_SECRET_COUNT_KEYS.has(normalized)) {
    return null;
  }
  if (AUTH_HEADER_KEYS.has(normalized)) {
    return "auth_header";
  }
  if (COOKIE_HEADER_KEYS.has(normalized)) {
    return "cookie";
  }
  if (
    EXACT_SECRET_KEYS.has(normalized) ||
    SECRET_KEY_SUFFIXES.some((suffix) => normalized.endsWith(suffix))
  ) {
    return "secret_key";
  }
  if (
    typeof value === "string" &&
    value.length >= 16 &&
    !isRedactedPlaceholder(value) &&
    SECRET_HINT_PARTS.some((part) => normalized.includes(part)) &&
    shannonEntropy(value) >= 3.3
  ) {
    return "secret_key";
  }
  return null;
}

/** Return the built-in ordered list of ReplayOS redaction rules. */
export function defaultRules(): RedactionRule[] {
  return [
    new RegexRedactionRule(
      "private_key",
      /-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----(?:[\s\S]*?-----END (?:[A-Z0-9 ]+ )?PRIVATE KEY-----)?/g,
    ),
    new RegexRedactionRule(
      "auth_header",
      /^((?:proxy-)?authorization\s*:\s*)([^\r\n]+)$/gim,
      2,
    ),
    new RegexRedactionRule("cookie", /^((?:set-)?cookie\s*:\s*)([^\r\n]+)$/gim, 2),
    new RegexRedactionRule("aws_key", /\b(?:AKIA|ASIA)[0-9A-Z]{16}\b/g),
    new RegexRedactionRule(
      "github_token",
      /\b(?:gh[pousr]_[A-Za-z0-9_]{36,}|github_pat_[A-Za-z0-9_]{22,})\b/g,
    ),
    new RegexRedactionRule("anthropic_key", /\bsk-ant-[A-Za-z0-9_-]{20,}\b/g),
    new RegexRedactionRule("openai_key", /\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}\b/g),
    new RegexRedactionRule(
      "jwt",
      /\beyJ[A-Za-z0-9_-]{4,}\.eyJ[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{4,}\b/g,
    ),
    new InlineKeySecretRule(),
  ];
}

/** Validate and compile a user-defined regex redaction rule safely. */
export function compileCustomRule(pattern: string | RegExp, ruleType = "custom"): RegexRedactionRule {
  const cleanType = ruleType.trim();
  if (!cleanType || !/^[a-zA-Z0-9_-]+$/.test(cleanType)) {
    throw new InvalidRedactionPatternError(
      `Invalid redaction ruleType '${ruleType}'; use letters, digits, '_' or '-'`,
    );
  }

  let compiled: RegExp;
  if (pattern instanceof RegExp) {
    if (!pattern.source || pattern.source === "(?:)") {
      throw new InvalidRedactionPatternError("Custom redaction pattern must not be empty");
    }
    compiled = new RegExp(pattern.source, pattern.flags);
  } else {
    if (!pattern) {
      throw new InvalidRedactionPatternError("Custom redaction pattern must not be empty");
    }
    try {
      compiled = new RegExp(pattern);
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      throw new InvalidRedactionPatternError(`Invalid custom regex pattern: ${message}`);
    }
  }

  const emptyProbe = new RegExp(compiled.source, compiled.flags.replace(/[gy]/g, ""));
  if (emptyProbe.test("")) {
    throw new InvalidRedactionPatternError(
      "Custom redaction pattern must not match an empty string",
    );
  }

  return new RegexRedactionRule(cleanType, compiled);
}

/** User-defined regex redaction pattern configuration. */
export interface CustomPattern {
  pattern: string | RegExp;
  ruleType?: string;
}

function isPlainRecord(value: unknown): value is Record<string, unknown> {
  if (value === null || typeof value !== "object" || Array.isArray(value)) {
    return false;
  }
  const proto = Object.getPrototypeOf(value) as object | null;
  return proto === Object.prototype || proto === null;
}

/** Applies ordered redaction rules recursively over objects, arrays, and strings. */
export class RedactionEngine {
  readonly rules: readonly RedactionRule[];

  constructor(rules: readonly RedactionRule[] = defaultRules()) {
    this.rules = [...rules];
  }

  /** Build a RedactionEngine combining built-in rules with custom patterns. */
  static fromCustomPatterns(patterns: readonly (CustomPattern | string | RegExp)[]): RedactionEngine {
    const compiledCustom = patterns.map((item) => {
      if (typeof item === "string" || item instanceof RegExp) {
        return compileCustomRule(item);
      }
      return compileCustomRule(item.pattern, item.ruleType ?? "custom");
    });
    return new RedactionEngine([...defaultRules(), ...compiledCustom]);
  }

  /** Apply all string rules sequentially to a single string. */
  redactString(value: string): string {
    let current = value;
    for (const rule of this.rules) {
      current = rule.redactString(current).value;
    }
    return current;
  }

  /** Recursively redact secrets inside plain objects, arrays, and strings without mutating input. */
  redactValue<T>(value: T): T {
    if (typeof value === "string") {
      return this.redactString(value) as T;
    }
    if (Array.isArray(value)) {
      return value.map((item: unknown) => this.redactValue(item)) as T;
    }
    if (isPlainRecord(value)) {
      const redacted: Record<string, unknown> = {};
      for (const [key, item] of Object.entries(value)) {
        const keyRuleType = classifySecretKey(key, item);
        if (keyRuleType !== null && item !== null && item !== undefined) {
          if (typeof item === "string" && isRedactedPlaceholder(item)) {
            redacted[key] = item;
          } else {
            redacted[key] = formatRedacted(keyRuleType);
          }
        } else {
          redacted[key] = this.redactValue(item);
        }
      }
      return redacted as T;
    }
    return value;
  }
}

const DEFAULT_ENGINE = new RedactionEngine();

/** Return a copy of `event` with `payload` and `metadata` redacted. */
export function redactEvent(event: Event, engine: RedactionEngine = DEFAULT_ENGINE): Event {
  return {
    ...event,
    payload: engine.redactValue(event.payload) as EventPayload,
    metadata: engine.redactValue(event.metadata),
  };
}
