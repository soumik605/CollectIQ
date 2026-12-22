import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { type Observable, of } from 'rxjs';
import { afterEach, describe, expect, it, vi } from 'vitest';

import type { CollectionSummary } from '../../core/collections/collection.models';
import { CollectionListChanges } from '../../core/collections/collection-list-changes';
import { CollectionsService } from '../../core/collections/collections.service';
import { UserService } from '../../core/users/user.service';
import { initialsOf, Sidebar, SIDEBAR_COLLAPSED_KEY } from './sidebar';

function summary(id: string, name: string): CollectionSummary {
  return {
    id,
    name,
    description: null,
    postman_id: null,
    source: 'file',
    source_filename: null,
    request_count: 1,
    archived_count: 0,
    folder_count: 0,
    created_at: '2026-12-22T10:00:00Z',
  };
}

async function setup(list: () => Observable<CollectionSummary[]>) {
  TestBed.configureTestingModule({
    providers: [
      provideRouter([]),
      { provide: CollectionsService, useValue: { list } },
      {
        provide: UserService,
        useValue: {
          getCurrentUser: () =>
            of({ id: '1', email: 'default@collectiq.local', display_name: 'Default User' }),
        },
      },
    ],
  });
  const fixture = TestBed.createComponent(Sidebar);
  await fixture.whenStable();
  return { fixture, element: fixture.nativeElement as HTMLElement };
}

const collectionNames = (element: HTMLElement) =>
  [...element.querySelectorAll('.collection-link')].map((link) => link.textContent.trim());

describe('Sidebar', () => {
  afterEach(() => {
    localStorage.clear();
  });

  it('lists the collections for a quick switch, and reloads them when the list changes', async () => {
    const list = vi
      .fn<() => Observable<CollectionSummary[]>>()
      .mockReturnValueOnce(of([summary('a', 'Banking API')]))
      .mockReturnValue(of([summary('b', 'Store API'), summary('a', 'Banking API')]));
    const { fixture, element } = await setup(list);

    expect(collectionNames(element)).toEqual(['Banking API']);
    expect(element.querySelector('.collection-link')?.getAttribute('href')).toBe('/collections/a');

    TestBed.inject(CollectionListChanges).notify();
    await fixture.whenStable();

    expect(collectionNames(element)).toEqual(['Store API', 'Banking API']);
  });

  it('shows the user with their initials', async () => {
    const { element } = await setup(() => of([]));

    expect(element.querySelector('.user')?.textContent).toContain('Default User');
    expect(element.querySelector('.avatar')?.textContent.trim()).toBe('DU');
    expect(element.querySelector('.section-title')).toBeNull(); // no collections, no list
  });

  it('collapses to icons and remembers the choice', async () => {
    const { fixture, element } = await setup(() => of([summary('a', 'Banking API')]));
    const toggle = element.querySelector<HTMLButtonElement>('.toggle');

    toggle?.click();
    await fixture.whenStable();

    expect(element.classList).toContain('collapsed');
    expect(toggle?.getAttribute('aria-label')).toBe('Expand sidebar');
    expect(element.querySelector('.collections')).toBeNull();
    expect(localStorage.getItem(SIDEBAR_COLLAPSED_KEY)).toBe('true');
  });

  it('starts collapsed when it was collapsed last time', async () => {
    localStorage.setItem(SIDEBAR_COLLAPSED_KEY, 'true');
    const { element } = await setup(() => of([]));

    expect(element.classList).toContain('collapsed');
  });
});

describe('initialsOf', () => {
  it('takes the first letters of the first two words', () => {
    expect(initialsOf('Default User')).toBe('DU');
    expect(initialsOf('  ada  lovelace byron ')).toBe('AL');
    expect(initialsOf('')).toBe('');
  });
});
