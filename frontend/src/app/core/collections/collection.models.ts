/** Mirrors the backend's collection responses. */

export interface CollectionSummary {
  id: string;
  name: string;
  description: string | null;
  postman_id: string | null;
  source: 'file' | 'paste';
  source_filename: string | null;
  request_count: number;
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
}

export interface RequestOverview {
  id: string;
  collection_id: string;
  name: string;
  method: string;
  url: string | null;
  path: string | null;
  description: string | null;
  postman_id: string | null;
  /** Names of the folders it is in, outermost first. */
  folders: string[];
}
