import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import type { Observable } from 'rxjs';

import { API_BASE_URL } from '../api/api-config';
import type {
  ArchivedRequest,
  CollectionImportResult,
  CollectionItem,
  CollectionSummary,
  RequestDetail,
} from './collection.models';

@Injectable({ providedIn: 'root' })
export class CollectionsService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = inject(API_BASE_URL);

  /** The user's collections, newest first. */
  list(): Observable<CollectionSummary[]> {
    return this.http.get<CollectionSummary[]>(`${this.baseUrl}/collections`);
  }

  get(collectionId: string): Observable<CollectionSummary> {
    return this.http.get<CollectionSummary>(
      `${this.baseUrl}/collections/${encodeURIComponent(collectionId)}`,
    );
  }

  /** Every folder and request of a collection, as a flat list. */
  getItems(collectionId: string): Observable<CollectionItem[]> {
    return this.http.get<CollectionItem[]>(
      `${this.baseUrl}/collections/${encodeURIComponent(collectionId)}/items`,
    );
  }

  /** One request with what it inherits from its folders and the collection. */
  getRequest(collectionId: string, requestId: string): Observable<RequestDetail> {
    return this.http.get<RequestDetail>(this.requestUrl(collectionId, requestId));
  }

  /** Archived requests, most recently archived first. */
  getArchived(collectionId: string): Observable<ArchivedRequest[]> {
    return this.http.get<ArchivedRequest[]>(
      `${this.baseUrl}/collections/${encodeURIComponent(collectionId)}/archived`,
    );
  }

  /** Hides a request from browsing and search; its definition is kept. */
  archiveRequest(collectionId: string, requestId: string): Observable<RequestDetail> {
    return this.http.post<RequestDetail>(`${this.requestUrl(collectionId, requestId)}/archive`, {});
  }

  restoreRequest(collectionId: string, requestId: string): Observable<RequestDetail> {
    return this.http.post<RequestDetail>(`${this.requestUrl(collectionId, requestId)}/restore`, {});
  }

  /** Corrects a request's version; null marks it as unknown. */
  assignVersion(
    collectionId: string,
    requestId: string,
    version: string | null,
  ): Observable<RequestDetail> {
    return this.http.put<RequestDetail>(`${this.requestUrl(collectionId, requestId)}/version`, {
      version,
    });
  }

  /** Drops the user's correction, going back to the detected version. */
  resetVersion(collectionId: string, requestId: string): Observable<RequestDetail> {
    return this.http.delete<RequestDetail>(`${this.requestUrl(collectionId, requestId)}/version`);
  }

  /** Uploads a Postman v2.1 collection file. */
  importFile(file: File): Observable<CollectionImportResult> {
    const form = new FormData();
    form.append('file', file, file.name);
    return this.http.post<CollectionImportResult>(`${this.baseUrl}/collections/import/file`, form);
  }

  private requestUrl(collectionId: string, requestId: string): string {
    return `${this.baseUrl}/collections/${encodeURIComponent(collectionId)}/requests/${encodeURIComponent(requestId)}`;
  }

  /** Imports a Postman v2.1 collection pasted as JSON text. */
  importText(content: string): Observable<CollectionImportResult> {
    return this.http.post<CollectionImportResult>(`${this.baseUrl}/collections/import/text`, {
      content,
    });
  }
}
