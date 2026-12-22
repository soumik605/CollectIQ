import { provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { firstValueFrom } from 'rxjs';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';

import { API_BASE_URL } from '../api/api-config';
import type { CollectionImportResult } from './collection.models';
import { CollectionsService } from './collections.service';

const imported: CollectionImportResult = {
  id: '7d1c0f9e-5b1a-4f4e-9d38-0f6f1d2b8a11',
  name: 'Petstore',
  description: null,
  postman_id: null,
  source: 'paste',
  source_filename: null,
  request_count: 3,
  archived_count: 0,
  folder_count: 1,
  warnings: [],
  created_at: '2026-12-22T10:00:00Z',
};

describe('CollectionsService', () => {
  let service: CollectionsService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: API_BASE_URL, useValue: 'http://api.test/api/v1' },
      ],
    });
    service = TestBed.inject(CollectionsService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('lists collections', async () => {
    const result = firstValueFrom(service.list());

    http.expectOne('http://api.test/api/v1/collections').flush([imported]);

    expect(await result).toEqual([imported]);
  });

  it('loads a collection, its items and one request by ID', () => {
    service.get('c-1').subscribe();
    service.getItems('c-1').subscribe();
    service.getRequest('c-1', 'r/2').subscribe();

    http.expectOne('http://api.test/api/v1/collections/c-1').flush(imported);
    http.expectOne('http://api.test/api/v1/collections/c-1/items').flush([]);
    // IDs are encoded, so a malformed one cannot change the path.
    http.expectOne('http://api.test/api/v1/collections/c-1/requests/r%2F2').flush({});
  });

  it('uploads a file as multipart form data', async () => {
    const file = new File(['{}'], 'petstore.json', { type: 'application/json' });
    const result = firstValueFrom(service.importFile(file));

    const request = http.expectOne('http://api.test/api/v1/collections/import/file');
    expect(request.request.method).toBe('POST');
    const body = request.request.body as FormData;
    expect((body.get('file') as File).name).toBe('petstore.json');
    request.flush(imported);

    expect(await result).toEqual(imported);
  });

  it('sends pasted JSON as the content of a JSON body', async () => {
    const result = firstValueFrom(service.importText('{"info": {}}'));

    const request = http.expectOne('http://api.test/api/v1/collections/import/text');
    expect(request.request.body).toEqual({ content: '{"info": {}}' });
    request.flush(imported);

    expect(await result).toEqual(imported);
  });

  it('archives, restores and re-versions a request', () => {
    const base = 'http://api.test/api/v1/collections/c-1/requests/r-1';
    service.getArchived('c-1').subscribe();
    service.archiveRequest('c-1', 'r-1').subscribe();
    service.restoreRequest('c-1', 'r-1').subscribe();
    service.assignVersion('c-1', 'r-1', 'v2').subscribe();
    service.assignVersion('c-1', 'r-1', null).subscribe();
    service.resetVersion('c-1', 'r-1').subscribe();

    http.expectOne('http://api.test/api/v1/collections/c-1/archived').flush([]);
    expect(http.expectOne(`${base}/archive`).request.method).toBe('POST');
    expect(http.expectOne(`${base}/restore`).request.method).toBe('POST');
    const [assign, unknown] = http.match({ url: `${base}/version`, method: 'PUT' });
    expect(assign.request.body).toEqual({ version: 'v2' });
    expect(unknown.request.body).toEqual({ version: null });
    expect(http.expectOne({ url: `${base}/version`, method: 'DELETE' }).request.method).toBe(
      'DELETE',
    );
  });
});
