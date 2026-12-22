import { HttpErrorResponse } from '@angular/common/http';
import { CdkVirtualScrollViewport } from '@angular/cdk/scrolling';
import { TestBed } from '@angular/core/testing';
import { provideRouter, withComponentInputBinding, withRouterConfig } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';
import { of, throwError } from 'rxjs';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { CollectionChanges } from '../../core/collections/collection-changes';
import type { CollectionItem, CollectionSummary } from '../../core/collections/collection.models';
import { CollectionsService } from '../../core/collections/collections.service';
import { CollectionPage } from './collection-page';
import { RequestDetailPage } from '../request-detail/request-detail-page';
import { restoreOrder } from '../request-detail/request-detail.testing';

const summary: CollectionSummary = {
  id: 'c-1',
  name: 'Shop API',
  description: null,
  postman_id: null,
  source: 'file',
  source_filename: 'shop.json',
  request_count: 3,
  archived_count: 0,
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
    version: null,
  },
  {
    id: 'f-archive',
    parent_id: 'f-orders',
    kind: 'folder',
    position: 1,
    name: 'Archive',
    method: null,
    path: null,
    version: null,
  },
  {
    id: 'r-list',
    parent_id: 'f-orders',
    kind: 'request',
    position: 0,
    name: 'List orders',
    method: 'GET',
    path: '/orders',
    version: null,
  },
  {
    id: 'r-restore',
    parent_id: 'f-archive',
    kind: 'request',
    position: 0,
    name: 'Restore order',
    method: 'POST',
    path: '/orders/:id/restore',
    version: null,
  },
  {
    id: 'r-health',
    parent_id: null,
    kind: 'request',
    position: 1,
    name: 'Health check',
    method: 'GET',
    path: '/health',
    version: null,
  },
];

interface Setup {
  summary?: CollectionSummary;
  items?: CollectionItem[];
  fail?: boolean;
}

async function open(url: string, setup: Setup = {}) {
  const requested: string[] = [];
  let itemLoads = 0;
  TestBed.configureTestingModule({
    providers: [
      provideRouter(
        [
          {
            path: 'collections/:collectionId',
            component: CollectionPage,
            children: [{ path: 'requests/:requestId', component: RequestDetailPage }],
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
          getItems: () => {
            itemLoads += 1;
            return of(setup.items ?? items);
          },
          getRequest: (_collectionId: string, requestId: string) => {
            requested.push(requestId);
            return of(restoreOrder);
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
  /** Clicks a button by its aria-label, such as an icon button. */
  const press = async (label: string) => {
    const button = page.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`);
    if (!button) throw new Error(`No button labelled "${label}"`);
    button.click();
    await settle();
  };
  const openFilters = async () => {
    if (!page.querySelector('.filters')) await press('Filters');
  };
  const filterText = async (value: string) => {
    const input = page.querySelector<HTMLInputElement>('input[type="search"]');
    if (!input) throw new Error('No text filter');
    input.value = value;
    input.dispatchEvent(new Event('input'));
    await settle();
  };
  const selectVersion = async (label: string) => {
    await openFilters();
    const select = Array.from(page.querySelectorAll('label'))
      .find((l) => l.textContent.includes('Version'))
      ?.querySelector('select');
    if (!select) throw new Error('No version filter');
    const option = Array.from(select.options).find((o) => o.textContent.trim().startsWith(label));
    if (!option) throw new Error(`No version option "${label}"`);
    select.value = option.value;
    select.dispatchEvent(new Event('change'));
    await settle();
  };
  const notifyChange = async () => {
    harness.routeDebugElement?.injector.get(CollectionChanges).notify();
    await settle();
  };
  return {
    harness,
    page,
    rows,
    click,
    settle,
    press,
    openFilters,
    filterText,
    requested,
    selectVersion,
    notifyChange,
    itemLoads: () => itemLoads,
  };
}

describe('CollectionPage', () => {
  beforeEach(() => {
    // jsdom has no layout, so give the virtual scroll viewport room for every row.
    vi.spyOn(CdkVirtualScrollViewport.prototype, 'measureViewportSize').mockReturnValue(1000);
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('shows the name, counts and the tree with top-level folders open', async () => {
    const { page, rows } = await open('/collections/c-1');

    expect(page.querySelector('h1')?.textContent).toBe('Shop API');
    expect(page.querySelector('.stats')?.textContent).toContain('3 requests');
    expect(rows()).toEqual(['Orders 2', 'GET List orders', 'Archive 1', 'GET Health check']);
  });

  it('keeps the import details and the filters closed until asked for', async () => {
    const { page, press } = await open('/collections/c-1');
    expect(page.querySelector('.about')).toBeNull();
    expect(page.querySelector('.filters')).toBeNull();

    await press('About this collection');
    expect(page.querySelector('.about')?.textContent).toContain('Imported');

    await press('Filters');
    expect(page.querySelector('.filters')?.textContent).toContain('Collection order');
  });

  it('expands and collapses every folder with one button', async () => {
    const { rows, press } = await open('/collections/c-1');

    await press('Collapse all folders');
    expect(rows()).toEqual(['Orders 2', 'GET Health check']);

    await press('Expand all folders');
    expect(rows()).toContain('POST Restore order');
  });

  it('filters by text in names and paths, then clears it', async () => {
    const { page, rows, filterText, settle } = await open('/collections/c-1');

    await filterText('restore');
    expect(rows()).toEqual(['Orders 1', 'Archive 1', 'POST Restore order']);

    await filterText('nothing like this');
    expect(page.textContent).toContain('No matching requests');
    const clear = Array.from(page.querySelectorAll('button')).find(
      (button) => button.textContent.trim() === 'Clear filters',
    );
    clear?.click();
    await settle();

    expect(rows()).toContain('GET Health check');
    expect(page.querySelector<HTMLInputElement>('input[type="search"]')?.value).toBe('');
  });

  it('opens and closes a folder', async () => {
    const { rows, click } = await open('/collections/c-1');

    await click('Archive');
    expect(rows()).toContain('POST Restore order');

    await click('Orders');
    expect(rows()).toEqual(['Orders 2', 'GET Health check']);
  });

  it('filters by method, opens the folders that hold matches and counts the filter', async () => {
    const { page, rows, click, openFilters } = await open('/collections/c-1');

    await openFilters();
    await click('POST');

    expect(rows()).toEqual(['Orders 1', 'Archive 1', 'POST Restore order']);
    expect(page.querySelector('.filters-toggle .badge')?.textContent).toBe('1');
  });

  it('loads the selected request from its own endpoint and opens its folders', async () => {
    const { page, rows, requested } = await open('/collections/c-1/requests/r-restore');

    expect(requested).toEqual(['r-restore']);
    expect(rows()).toContain('POST Restore order');
    expect(page.querySelector('.request.selected')?.textContent).toContain('Restore order');
    expect(page.querySelector('app-request-detail-page h2')?.textContent).toBe('Restore order');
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
    expect(rows()).toEqual(['Orders 0']);
  });

  it('shows an error for an unknown collection', async () => {
    const { page } = await open('/collections/missing', { fail: true });

    expect(page.textContent).toContain('This collection does not exist.');
  });

  describe('versions and archive', () => {
    const versioned = items.map((item) =>
      item.id === 'r-restore' ? { ...item, version: 'v2' } : item,
    );

    it('hides the version filter when no request has a version', async () => {
      const { page, openFilters } = await open('/collections/c-1');
      await openFilters();

      expect(page.textContent).not.toContain('All versions');
    });

    it('filters by version, keeping the folders, and tags requests', async () => {
      const { page, rows, selectVersion } = await open('/collections/c-1', { items: versioned });

      await selectVersion('v2');
      expect(rows()).toEqual(['Orders 1', 'Archive 1', 'POST Restore order']);
      expect(page.querySelector('.request .version')?.textContent.trim()).toBe('v2');

      await selectVersion('Unknown version');
      expect(rows()).toEqual(['Orders 1', 'GET List orders', 'GET Health check']);
    });

    it('links to the archived requests when there are some', async () => {
      const { page } = await open('/collections/c-1', {
        summary: { ...summary, archived_count: 2 },
      });

      const link = page.querySelector('.archived-link');
      expect(link?.textContent.replace(/\s+/g, ' ').trim()).toBe('Archived 2');
      expect(link?.getAttribute('href')).toBe('/collections/c-1/archived');
    });

    it('reloads after a change without closing open folders', async () => {
      const { rows, click, notifyChange, itemLoads } = await open('/collections/c-1');
      await click('Archive');
      expect(rows()).toContain('POST Restore order');

      await notifyChange();

      expect(itemLoads()).toBe(2);
      expect(rows()).toContain('POST Restore order');
    });
  });
});
