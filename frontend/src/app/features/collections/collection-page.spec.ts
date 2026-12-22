import { HttpErrorResponse } from '@angular/common/http';
import { CdkVirtualScrollViewport } from '@angular/cdk/scrolling';
import { TestBed } from '@angular/core/testing';
import { provideRouter, withComponentInputBinding, withRouterConfig } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { of, throwError } from 'rxjs';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import type {
  CollectionItem,
  CollectionSummary,
  RequestOverview,
} from '../../core/collections/collection.models';
import { CollectionsService } from '../../core/collections/collections.service';
import { CollectionPage } from './collection-page';
import { RequestOverviewPanel } from './request-overview-panel';

const summary: CollectionSummary = {
  id: 'c-1',
  name: 'Shop API',
  description: null,
  postman_id: null,
  source: 'file',
  source_filename: 'shop.json',
  request_count: 3,
  folder_count: 2,
  created_at: '2026-12-22T10:00:00Z',
};

const items: CollectionItem[] = [
  {
    id: 'f-orders',
    parent_id: null,
    kind: 'folder',
    position: 0,
    name: 'Orders',
    method: null,
    path: null,
  },
  {
    id: 'f-archive',
    parent_id: 'f-orders',
    kind: 'folder',
    position: 1,
    name: 'Archive',
    method: null,
    path: null,
  },
  {
    id: 'r-list',
    parent_id: 'f-orders',
    kind: 'request',
    position: 0,
    name: 'List orders',
    method: 'GET',
    path: '/orders',
  },
  {
    id: 'r-restore',
    parent_id: 'f-archive',
    kind: 'request',
    position: 0,
    name: 'Restore order',
    method: 'POST',
    path: '/orders/:id/restore',
  },
  {
    id: 'r-health',
    parent_id: null,
    kind: 'request',
    position: 1,
    name: 'Health check',
    method: 'GET',
    path: '/health',
  },
];

const restore: RequestOverview = {
  id: 'r-restore',
  collection_id: 'c-1',
  name: 'Restore order',
  method: 'POST',
  url: '{{baseUrl}}/orders/:id/restore',
  path: '/orders/:id/restore',
  description: 'Undo a cancellation.',
  postman_id: null,
  folders: ['Orders', 'Archive'],
};

interface Setup {
  summary?: CollectionSummary;
  items?: CollectionItem[];
  fail?: boolean;
}

async function open(url: string, setup: Setup = {}) {
  const requested: string[] = [];
  TestBed.configureTestingModule({
    providers: [
      provideRouter(
        [
          {
            path: 'collections/:collectionId',
            component: CollectionPage,
            children: [{ path: 'requests/:requestId', component: RequestOverviewPanel }],
          },
        ],
        // The same router settings as app.config.ts.
        withComponentInputBinding(),
        withRouterConfig({ paramsInheritanceStrategy: 'always' }),
      ),
      {
        provide: CollectionsService,
        useValue: {
          get: () =>
            setup.fail
              ? throwError(
                  () =>
                    new HttpErrorResponse({
                      status: 404,
                      error: {
                        error: { code: 'not_found', message: 'This collection does not exist.' },
                      },
                    }),
                )
              : of(setup.summary ?? summary),
          getItems: () => of(setup.items ?? items),
          getRequest: (_collectionId: string, requestId: string) => {
            requested.push(requestId);
            return of(restore);
          },
        },
      },
    ],
  });
  const harness = await RouterTestingHarness.create();
  // The virtual scroll viewport renders its rows on the next animation frame.
  const settle = async () => {
    await harness.fixture.whenStable();
    await new Promise((resolve) => requestAnimationFrame(resolve));
    await harness.fixture.whenStable();
  };
  await harness.navigateByUrl(url);
  await settle();
  const page = harness.routeNativeElement;
  if (!page) throw new Error('The route rendered nothing');
  // "GET List orders" for a request, "Orders 2" for a folder (name and request count).
  const rows = () =>
    Array.from(page.querySelectorAll('.row'), (row) =>
      Array.from(row.querySelectorAll('app-method-badge, .name, .count'), (part) =>
        part.textContent.trim(),
      ).join(' '),
    );
  const click = async (text: string) => {
    const target = Array.from(
      page.querySelectorAll<HTMLElement>('.row button, .row a, .chip'),
    ).find((element) => element.textContent.includes(text));
    if (!target) throw new Error(`Nothing to click containing "${text}"`);
    target.click();
    await settle();
  };
  return { harness, page, rows, click, requested };
}

describe('CollectionPage', () => {
  beforeEach(() => {
    // jsdom has no layout, so give the virtual scroll viewport room for every row.
    vi.spyOn(CdkVirtualScrollViewport.prototype, 'measureViewportSize').mockReturnValue(1000);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('shows the summary and the tree with top-level folders open', async () => {
    const { page, rows } = await open('/collections/c-1');

    expect(page.querySelector('h1')?.textContent).toBe('Shop API');
    expect(page.querySelector('.meta')?.textContent).toContain('3 requests');
    expect(rows()).toEqual(['Orders 2', 'GET List orders', 'Archive 1', 'GET Health check']);
  });

  it('opens and closes a folder', async () => {
    const { rows, click } = await open('/collections/c-1');

    await click('Archive');
    expect(rows()).toContain('POST Restore order');

    await click('Orders');
    expect(rows()).toEqual(['Orders 2', 'GET Health check']);
  });

  it('filters by method and opens the folders that hold matches', async () => {
    const { rows, click } = await open('/collections/c-1');

    await click('POST');

    expect(rows()).toEqual(['Orders 1', 'Archive 1', 'POST Restore order']);
  });

  it('loads the selected request from its own endpoint and opens its folders', async () => {
    const { page, rows, requested } = await open('/collections/c-1/requests/r-restore');

    expect(requested).toEqual(['r-restore']);
    expect(rows()).toContain('POST Restore order');
    expect(page.querySelector('.request.selected')?.textContent).toContain('Restore order');
    expect(page.querySelector('app-request-overview-panel')?.textContent).toContain(
      '{{baseUrl}}/orders/:id/restore',
    );
    expect(page.querySelector('.folders')?.textContent).toBe('Orders / Archive');
  });

  it('explains an empty collection', async () => {
    const { page } = await open('/collections/c-1', {
      summary: { ...summary, request_count: 0, folder_count: 0 },
      items: [],
    });

    expect(page.textContent).toContain('This collection is empty');
  });

  it('notes a collection with folders but no requests', async () => {
    const { page, rows } = await open('/collections/c-1', {
      summary: { ...summary, request_count: 0, folder_count: 1 },
      items: [{ ...items[0], id: 'f-only' }],
    });

    expect(page.textContent).toContain('This collection has folders but no requests.');
    expect(rows()).toEqual(['Orders empty']);
  });

  it('shows an error for an unknown collection', async () => {
    const { page } = await open('/collections/missing', { fail: true });

    expect(page.textContent).toContain('This collection does not exist.');
  });
});
