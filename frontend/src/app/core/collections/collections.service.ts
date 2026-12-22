import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import type { Observable } from 'rxjs';

import { API_BASE_URL } from '../api/api-config';
import type { CollectionImportResult } from './collection.models';

@Injectable({ providedIn: 'root' })
export class CollectionsService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = inject(API_BASE_URL);

  /** Uploads a Postman v2.1 collection file. */
  importFile(file: File): Observable<CollectionImportResult> {
    const form = new FormData();
    form.append('file', file, file.name);
    return this.http.post<CollectionImportResult>(`${this.baseUrl}/collections/import/file`, form);
  }

  /** Imports a Postman v2.1 collection pasted as JSON text. */
  importText(content: string): Observable<CollectionImportResult> {
    return this.http.post<CollectionImportResult>(`${this.baseUrl}/collections/import/text`, {
      content,
    });
  }
}
