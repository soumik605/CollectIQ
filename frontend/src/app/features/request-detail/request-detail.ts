/** Pure functions that turn a request's stored details into what the detail view shows. */

import type {
  AuthParameter,
  BodyField,
  KeyValue,
  RequestBody,
  RequestDetail,
  RequestVersion,
  ResolvedAuth,
  ScopedVariable,
  Variable,
} from '../../core/collections/collection.models';
import type { KeyValueRow } from '../../shared/ui/key-value-table/key-value-table';
import {
  displayValue,
  isDynamicVariable,
  isSecretVariable,
  looksSecret,
  placeholderNames,
  scopeLabel,
} from '../../shared/ui/variable-text/placeholders';

export function keyValueRows(pairs: readonly KeyValue[], { mask = false } = {}): KeyValueRow[] {
  return pairs.map((pair) => ({
    key: pair.key,
    value: pair.value ?? '',
    description: pair.description,
    required: pair.required,
    disabled: pair.disabled,
    secret: mask && looksSecret(pair.key),
  }));
}

export function variableRows(variables: readonly Variable[]): KeyValueRow[] {
  return variables.map((variable) => ({
    key: variable.key,
    value: displayValue(variable.value),
    description: variable.description,
    required: variable.required,
    disabled: variable.disabled,
  }));
}

export function bodyFieldRows(fields: readonly BodyField[]): KeyValueRow[] {
  return fields.map((field) => ({
    key: field.key,
    value: field.type === 'file' ? fileNames(field.src) : (field.value ?? ''),
    description: field.description,
    required: field.required,
    disabled: field.disabled,
    note: field.type === 'file' ? 'file' : undefined,
  }));
}

export function authParameterRows(parameters: readonly AuthParameter[]): KeyValueRow[] {
  return parameters.map((parameter) => ({
    key: parameter.key,
    value: displayValue(parameter.value),
    description: null,
    required: null,
    disabled: false,
    secret: looksSecret(parameter.key),
  }));
}

function fileNames(src: string | string[] | null): string {
  if (src === null) return '(no file chosen)';
  return Array.isArray(src) ? src.join(', ') : src;
}

/** Headers as they would be written in an HTTP request; disabled ones are commented out. */
export function headersAsText(headers: readonly KeyValue[]): string {
  return headers
    .map((header) => `${header.disabled ? '// ' : ''}${header.key ?? ''}: ${header.value ?? ''}`)
    .join('\n');
}

/** JSON text indented for reading, or null when the text is not valid JSON. */
export function prettyJson(text: string): string | null {
  try {
    return JSON.stringify(JSON.parse(text), null, 2);
  } catch {
    // Often a body with unquoted {{placeholders}}; the caller shows it as written.
    return null;
  }
}

/** The body as plain text, close to what is sent. */
export function bodyAsText(body: RequestBody): string {
  const enabled = body.fields.filter((field) => !field.disabled);
  switch (body.mode) {
    case 'raw':
      return body.raw ?? '';
    case 'urlencoded':
      return enabled.map((field) => `${field.key ?? ''}=${field.value ?? ''}`).join('&');
    case 'formdata':
      return enabled
        .map(
          (field) =>
            `${field.key ?? ''}: ${field.type === 'file' ? `@${fileNames(field.src)}` : (field.value ?? '')}`,
        )
        .join('\n');
    case 'file':
      return body.file_src ? `@${body.file_src}` : '(no file chosen)';
    case 'graphql': {
      const query = displayValue(body.graphql?.query);
      const variables = displayValue(body.graphql?.variables);
      return variables ? `${query}\n\nVariables:\n${variables}` : query;
    }
    default:
      return '';
  }
}

const BODY_MODES: Record<string, string> = {
  raw: 'Raw',
  urlencoded: 'URL-encoded form',
  formdata: 'Multipart form',
  file: 'Binary file',
  graphql: 'GraphQL',
};

export function bodyModeLabel(body: RequestBody | null): string | null {
  if (!body?.mode) return null;
  const label = BODY_MODES[body.mode] ?? body.mode;
  return body.mode === 'raw' && body.language ? `${label} (${body.language.toUpperCase()})` : label;
}

/** A word or two for the Body tab, such as "JSON" or "form". */
export function bodyHint(body: RequestBody | null): string | null {
  if (!body?.mode) return null;
  if (body.mode === 'raw') return body.language ? body.language.toUpperCase() : 'raw';
  return { urlencoded: 'form', formdata: 'form', graphql: 'GraphQL' }[body.mode] ?? body.mode;
}

const AUTH_TYPES: Record<string, string> = {
  noauth: 'No auth',
  apikey: 'API key',
  awsv4: 'AWS Signature',
  basic: 'Basic auth',
  bearer: 'Bearer token',
  digest: 'Digest auth',
  edgegrid: 'Akamai EdgeGrid',
  hawk: 'Hawk',
  jwt: 'JWT',
  ntlm: 'NTLM',
  oauth1: 'OAuth 1.0',
  oauth2: 'OAuth 2.0',
  asap: 'ASAP (Atlassian)',
};

export function authTypeLabel(type: string): string {
  return AUTH_TYPES[type] ?? type;
}

/** Where the request's auth comes from, in a sentence. */
export function authSource(resolved: ResolvedAuth): string {
  if (resolved.auth === null || resolved.scope === null) {
    return 'No auth is set on this request, its folders or the collection.';
  }
  return resolved.scope.level === 'request'
    ? 'Set on this request.'
    : `Inherited from ${scopeLabel(resolved.scope)}.`;
}

/** Every `{{placeholder}}` the request uses, in its URL, headers, body and auth. */
export function placeholdersUsed(request: RequestDetail): string[] {
  const texts: string[] = [];
  if (request.url) texts.push(request.url.raw);
  for (const header of request.headers) texts.push(header.key ?? '', header.value ?? '');
  if (request.body) {
    texts.push(request.body.raw ?? '', request.body.file_src ?? '');
    for (const field of request.body.fields) texts.push(field.key ?? '', field.value ?? '');
    texts.push(
      displayValue(request.body.graphql?.query),
      displayValue(request.body.graphql?.variables),
    );
  }
  for (const parameter of request.auth.auth?.parameters ?? []) {
    texts.push(displayValue(parameter.value));
  }
  return placeholderNames(texts);
}

/** The placeholders a request uses, each with the variable it resolves to in the collection. */
export function usedVariableRows(
  names: readonly string[],
  byName: ReadonlyMap<string, ScopedVariable>,
): KeyValueRow[] {
  return names.map((name) => {
    const variable = byName.get(name);
    const row: KeyValueRow = {
      key: name,
      value: variable ? displayValue(variable.value) : '',
      description: null,
      required: null,
      disabled: false,
      secret: variable ? isSecretVariable(variable) : false,
    };
    if (isDynamicVariable(name)) return { ...row, description: 'Generated by Postman at run time' };
    if (!variable) {
      return {
        ...row,
        description: 'Not defined in this collection: set by an environment, globals or a script',
        note: 'not defined here',
      };
    }
    return { ...row, description: `From ${scopeLabel(variable.scope)}` };
  });
}

/** Every collection and folder variable, outermost first, marked when a nearer one wins. */
export function scopedVariableRows(variables: readonly ScopedVariable[]): KeyValueRow[] {
  return variables.map((variable) => ({
    key: variable.key,
    value: displayValue(variable.value),
    description: [`From ${scopeLabel(variable.scope)}`, variable.description]
      .filter(Boolean)
      .join('. '),
    required: variable.required,
    disabled: variable.disabled,
    secret: isSecretVariable(variable),
    note: variable.overridden ? 'overridden' : undefined,
  }));
}

/** Labels a user may assign: letters, digits, dots, dashes and underscores, such as "v2". */
export const VERSION_LABEL = /^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$/;

/** Why the request has its version, in a sentence. */
export function versionExplanation(version: RequestVersion): string {
  const detected = detectedVersionText(version);
  if (version.assigned) {
    const set = version.value === null ? 'Marked as unknown by you.' : 'Set by you.';
    return `${set} ${detected}`;
  }
  return detected;
}

function detectedVersionText(version: RequestVersion): string {
  if (version.detected === null || version.source === null) {
    return 'No version was found in the URL path, the request name or its folders.';
  }
  const evidence = version.evidence ?? '';
  const where = {
    url: `the URL path segment “${evidence}”`,
    name: 'the request name',
    folder: `folder “${evidence}”`,
  }[version.source];
  return `Detected ${version.detected} from ${where}.`;
}
