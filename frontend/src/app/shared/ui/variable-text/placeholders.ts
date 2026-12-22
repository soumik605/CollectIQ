import type { ScopedVariable, Scope } from '../../../core/collections/collection.models';

/** A piece of text: plain, or a `{{name}}` placeholder. */
export interface TextPart {
  text: string;
  /** The placeholder's name, or null for plain text. */
  variable: string | null;
}

const PLACEHOLDER = /\{\{([^{}]+)\}\}/g;

/** Splits text into plain parts and `{{name}}` placeholders, in order. */
export function splitPlaceholders(text: string): TextPart[] {
  const parts: TextPart[] = [];
  let last = 0;
  for (const match of text.matchAll(PLACEHOLDER)) {
    if (match.index > last) parts.push({ text: text.slice(last, match.index), variable: null });
    parts.push({ text: match[0], variable: match[1].trim() });
    last = match.index + match[0].length;
  }
  if (last < text.length) parts.push({ text: text.slice(last), variable: null });
  return parts;
}

/** The distinct placeholder names in some texts, in order of first use. */
export function placeholderNames(texts: Iterable<string>): string[] {
  const names = new Set<string>();
  for (const text of texts) {
    for (const match of text.matchAll(PLACEHOLDER)) names.add(match[1].trim());
  }
  return [...names];
}

/** Postman fills `{{$guid}}`, `{{$timestamp}}` and the like itself when a request runs. */
export function isDynamicVariable(name: string): boolean {
  return name.startsWith('$');
}

const SECRET_KEY =
  /pass(word|wd)?|secret|token|api[-_ ]?key|private|credential|signature|session|cookie|authorization/i;

/** Whether a key names something that should not be shown at a glance, such as a password. */
export function looksSecret(key: string | null): boolean {
  return key !== null && SECRET_KEY.test(key);
}

/** Whether a value is only placeholders (and spaces), so it reveals nothing by itself. */
export function isOnlyPlaceholders(value: string): boolean {
  return value.replace(PLACEHOLDER, '').trim() === '' && value.trim() !== '';
}

/** Whether a variable's value should be hidden until the user asks to see it. */
export function isSecretVariable(variable: ScopedVariable): boolean {
  return variable.type === 'secret' || looksSecret(variable.key);
}

/** Any value as display text: strings as they are, anything else as JSON. */
export function displayValue(value: unknown): string {
  if (value === null || value === undefined) return '';
  if (typeof value === 'string') return value;
  return JSON.stringify(value);
}

/** "the collection “Shop API”", "folder “Admin”" or "this request". */
export function scopeLabel(scope: Scope): string {
  switch (scope.level) {
    case 'collection':
      return `the collection “${scope.name}”`;
    case 'folder':
      return `folder “${scope.name}”`;
    case 'request':
      return 'this request';
  }
}

/** The variable a placeholder resolves to: the nearest enabled definition. */
export function variablesByName(
  variables: readonly ScopedVariable[],
): ReadonlyMap<string, ScopedVariable> {
  const byName = new Map<string, ScopedVariable>();
  // Variables come outermost first, so later definitions are nearer and win.
  for (const variable of variables) {
    if (variable.key !== null && !variable.disabled) byName.set(variable.key, variable);
  }
  return byName;
}

/** What a placeholder means, for its tooltip. Secret-looking values are not shown. */
export function describePlaceholder(name: string, variable: ScopedVariable | undefined): string {
  if (isDynamicVariable(name)) {
    return `{{${name}}}: Postman generates this value when the request runs.`;
  }
  if (!variable) {
    return `{{${name}}}: not defined in this collection. It is set by an environment, globals or a script.`;
  }
  const value = isSecretVariable(variable) ? '(hidden)' : `“${displayValue(variable.value)}”`;
  return `{{${name}}} = ${value}, from ${scopeLabel(variable.scope)}`;
}
