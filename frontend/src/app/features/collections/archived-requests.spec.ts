import { HttpErrorResponse } from '@angular/common/http';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { of, throwError } from 'rxjs';
import { describe, expect, it } from 'vitest';

import { CollectionChanges } from '../../core/collections/collection-changes';
import type { ArchivedRequest } from '../../core/collections/collection.models';
import { CollectionsService } from '../../core/collections/collections.service';
import { ArchivedRequests } from './archived-requests';

const archived: ArchivedRequest[] = [
  {
    id: 'r-1',
    name: 'Get a balance (v1)',
    method: 'GET',
    path: '/v1/balance',
    version: 'v1',
    folders: ['Accounts', 'Legacy'],
    archived_at: '2026-12-22T10:00:00Z',
  },
  {
    id: 'r-2',
    name: 'Ping',
    method: 'GET',
    path: '/ping',
    version: null,
    folders: [],
    archived_at: '2026-12-21T10:00:00Z',
  },
];

async function open(list: ArchivedRequest[] = archived, { failRestore = false } = {}) {
  const restored: string[] = [];
  TestBed.configureTestingModule({
    providers: [
      provideRouter([]),
      CollectionChanges,
      {
        provide: CollectionsService,
        useValue: {
          getArchived: () => of(list),
          restoreRequest: (_collectionId: string, requestId: string) => {
            restored.push(requestId);
            return failRestore
              ? throwError(
                  () =>
                    new HttpErrorResponse({
                      status: 404,
                      error: { error: { code: 'not_found', message: 'This request is gone.' } },
                    }),
                )
              : of({});
          },
        },
      },
    ],
  });
  const fixture = TestBed.createComponent(ArchivedRequests);
  fixture.componentRef.setInput('collectionId', 'c-1');
  await fixture.whenStable();
  const page = fixture.nativeElement as HTMLElement;
  const names = () =>
    Array.from(page.querySelectorAll('.request .name'), (name) => name.textContent.trim());
  const restore = async (index: number) => {
    page.querySelectorAll<HTMLButtonElement>('.request button')[index].click();
    await fixture.whenStable();
  };
  return { page, names, restore, restored, changes: TestBed.inject(CollectionChanges) };
}

describe('ArchivedRequests', () => {
  it('lists archived requests with their folders, version and links to their details', async () => {
    const { page, names } = await open();

    expect(names()).toEqual(['Get a balance (v1)', 'Ping']);
    const meta = Array.from(page.querySelectorAll('.meta'), (m) =>
      m.textContent.replace(/\s+/g, ' ').trim(),
    );
    expect(meta[0]).toMatch(/^Accounts \/ Legacy · v1 · Archived /);
    expect(meta[1]).toMatch(/^Top level · Archived /);
    expect(page.querySelector('.request a')?.getAttribute('href')).toBe('/requests/r-1');
  });

  it('restores a request and tells the collection page', async () => {
    const { names, restore, restored, changes } = await open();

    await restore(0);

    expect(restored).toEqual(['r-1']);
    expect(names()).toEqual(['Ping']);
    expect(changes.count()).toBe(1);
  });

  it('keeps the request listed when restoring fails', async () => {
    const { page, names, restore, changes } = await open(archived, { failRestore: true });

    await restore(1);

    expect(names()).toEqual(['Get a balance (v1)', 'Ping']);
    expect(page.textContent).toContain('This request is gone.');
    expect(changes.count()).toBe(0);
  });

  it('explains an empty archive', async () => {
    const { page } = await open([]);

    expect(page.textContent).toContain('No archived requests');
  });
});
