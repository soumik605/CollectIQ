/** Mirrors the backend's collection responses. */

export interface CollectionSummary {
  id: string;
  name: string;
  description: string | null;
  postman_id: string | null;
  source: 'file' | 'paste';
  source_filename: string | null;
  /** Requests that are not archived. */
  request_count: number;
  archived_count: number;
  folder_count: number;
  /** When it was imported (ISO 8601). */
  created_at: string;
}

export interface CollectionImportResult extends CollectionSummary {
  /** Things worth knowing that did not stop the import, such as an empty collection. */
  warnings: string[];
}

export type ItemKind = 'folder' | 'request';

/** A folder or request. The tree is built from `parent_id` and `position`. */
export interface CollectionItem {
  id: string;
  parent_id: string | null;
  kind: ItemKind;
  position: number;
  name: string;
  method: string | null;
  path: string | null;
  /** Requests only: the version in effect, such as "v2"; null when unknown. */
  version: string | null;
}

/** An archived request, hidden from browsing until it is restored. */
export interface ArchivedRequest {
  id: string;
  name: string;
  method: string;
  path: string | null;
  version: string | null;
  /** Names of the folders it is in, outermost first. */
  folders: string[];
  /** When it was archived (ISO 8601). */
  archived_at: string;
}

/** Where a setting is defined: the collection, one of its folders or the request itself. */
export type ScopeLevel = 'collection' | 'folder' | 'request';

export interface Scope {
  level: ScopeLevel;
  name: string;
}

/** A header, query parameter or similar pair. */
export interface KeyValue {
  key: string | null;
  value: string | null;
  disabled: boolean;
  description: string | null;
  /** Set only when the collection's description says "Required" or "Optional"; never guessed. */
  required: boolean | null;
}

export interface Variable {
  key: string | null;
  value: unknown;
  type: string | null;
  disabled: boolean;
  description: string | null;
  required: boolean | null;
}

export interface ScopedVariable extends Variable {
  scope: Scope;
  /** A folder or request nearer to this request defines the same key. */
  overridden: boolean;
}

export interface AuthParameter {
  key: string;
  value: unknown;
  type: string | null;
}

export interface Auth {
  /** Postman's auth type, such as "bearer", "basic", "apikey" or "noauth". */
  type: string;
  parameters: AuthParameter[];
}

/** The auth a request is sent with. `scope` is null when nothing sets any auth. */
export interface ResolvedAuth {
  auth: Auth | null;
  scope: Scope | null;
}

export interface ScopedScript {
  /** "prerequest" or "test". */
  listen: string;
  source: string;
  disabled: boolean;
  scope: Scope;
}

export interface BodyField {
  key: string | null;
  value: string | null;
  /** "text" or "file". */
  type: string;
  src: string | string[] | null;
  content_type: string | null;
  disabled: boolean;
  description: string | null;
  required: boolean | null;
}

export interface RequestBody {
  /** raw, urlencoded, formdata, file or graphql; null when the collection sets none. */
  mode: string | null;
  raw: string | null;
  /** The raw body's language, such as "json". */
  language: string | null;
  fields: BodyField[];
  file_src: string | null;
  graphql: { query?: unknown; variables?: unknown } | null;
  disabled: boolean;
}

export interface RequestUrl {
  /** As written, with {{variables}} left in place. */
  raw: string;
  host: string | null;
  path: string;
  query: KeyValue[];
  /** Path variables, such as `:orderId`. */
  variables: Variable[];
}

/** Where a detected version was found. */
export type VersionSource = 'url' | 'name' | 'folder';

/** A request's version, and the evidence for it. */
export interface RequestVersion {
  /** The version in effect; null when unknown. */
  value: string | null;
  /** The user set `value` (possibly to unknown), overriding detection. */
  assigned: boolean;
  detected: string | null;
  source: VersionSource | null;
  /** The URL path segment, request name or folder name the version was found in. */
  evidence: string | null;
}

/** A saved example response. */
export interface RequestExample {
  name: string | null;
  status: string | null;
  code: number | null;
  headers: KeyValue[];
  body: string | null;
}

/** Everything about one request, read from the stored collection. */
export interface RequestDetail {
  id: string;
  collection_id: string;
  postman_id: string | null;
  /** Names of the folders it is in, outermost first. */
  folders: string[];
  name: string;
  description: string | null;
  method: string;
  url: RequestUrl | null;
  headers: KeyValue[];
  body: RequestBody | null;
  auth: ResolvedAuth;
  /** In the order Postman runs them: collection, then folders, then the request. */
  scripts: ScopedScript[];
  examples: RequestExample[];
  /** Collection and folder variables, outermost first. */
  variables: ScopedVariable[];
  version: RequestVersion;
  /** When it was archived (ISO 8601); null when it is not. */
  archived_at: string | null;
}
