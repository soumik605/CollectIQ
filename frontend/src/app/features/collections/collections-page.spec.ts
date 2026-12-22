import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { type Observable, of } from 'rxjs';
import { describe, expect, it } from 'vitest';

import type { CollectionSummary } from '../../core/collections/collection.models';
import { CollectionsService } from '../../core/collections/collections.service';
import { CollectionsPage } from './collections-page';

const shop: CollectionSummary = {
  id: 'c-1',
  name: 'Shop API',
  description: 'Orders and products.',
  postman_id: null,
  source: 'file',
  source_filename: 'shop.json',
  request_count: 7,
  archived_count: 0,
  folder_count: 1,
  created_at: '2026-12-22T10:00:00Z',
};

async function render(list: Observable<CollectionSummary[]>): Promise<HTMLElement> {
  TestBed.configureTestingModule({
    providers: [provideRouter([]), { provide: CollectionsService, useValue: { list: () => list } }],
  });
  const fixture = TestBed.createComponent(CollectionsPage);
  await fixture.whenStable();
  return fixture.nativeElement as HTMLElement;
}

describe('CollectionsPage', () => {
  it('lists collections with their counts, linking to each', async () => {
    const page = await render(of([shop]));
    const card = page.querySelector('a.card');

    expect(card?.getAttribute('href')).toBe('/collections/c-1');
    expect(card?.textContent).toContain('Shop API');
    expect(card?.textContent).toContain('Orders and products.');
    expect(card?.textContent).toContain('7 requests');
    expect(card?.textContent).toContain('1 folder ');
  });

  it('points to the import page when there are no collections', async () => {
    const page = await render(of([]));

    expect(page.textContent).toContain('No collections yet');
    expect(page.querySelector('.empty a')?.getAttribute('href')).toBe('/import');
  });
});
