/** Mirrors the backend's response to a successful collection import. */
export interface CollectionImportResult {
  id: string;
  name: string;
  description: string | null;
  postman_id: string | null;
  source: 'file' | 'paste';
  source_filename: string | null;
  request_count: number;
  folder_count: number;
  /** Things worth knowing that did not stop the import, such as an empty collection. */
  warnings: string[];
  created_at: string;
}
