import { HttpErrorResponse } from '@angular/common/http';
import { TestBed } from '@angular/core/testing';
import { of, throwError } from 'rxjs';
import { describe, expect, it } from 'vitest';

import { ChatService } from '../../core/chat/chat.service';
import { CollectionChanges } from '../../core/collections/collection-changes';
import type { RequestDetail } from '../../core/collections/collection.models';
import { CollectionsService } from '../../core/collections/collections.service';
import { RequestDetailPage } from './request-detail-page';
import { restoreOrder } from './request-detail.testing';

const archivedAt = '2026-12-22T10:00:00Z';

async function open(request: RequestDetail | 'missing' = restoreOrder, { failSaves = false } = {}) {
  /** The changes sent, such as "archive" or "version v3". */
  const saved: string[] = [];
  let current = request === 'missing' ? restoreOrder : request;
  const change = (name: string, apply: (detail: RequestDetail) => RequestDetail) => {
    saved.push(name);
    if (failSaves) {
      return throwError(
        () =>
          new HttpErrorResponse({
            status: 422,
            error: { error: { code: 'validation_error', message: 'The version is not valid.' } },
          }),
      );
    }
    current = apply(current);
    return of(current);
  };
  const withVersion = (value: string | null, assigned: boolean) => (detail: RequestDetail) => ({
    ...detail,
    version: { ...detail.version, value, assigned },
  });

  TestBed.configureTestingModule({
    providers: [
      CollectionChanges,
      {
        provide: ChatService,
        useValue: { history: () => of({ messages: [] }) },
      },
      {
        provide: CollectionsService,
        useValue: {
          getRequest: () =>
            request === 'missing'
              ? throwError(
                  () =>
                    new HttpErrorResponse({
                      status: 404,
                      error: {
                        error: {
                          code: 'not_found',
                          message: 'This request does not exist in the collection.',
                        },
                      },
                    }),
                )
              : of(request),
          archiveRequest: () =>
            change('archive', (detail) => ({ ...detail, archived_at: archivedAt })),
          restoreRequest: () => change('restore', (detail) => ({ ...detail, archived_at: null })),
          assignVersion: (_c: string, _r: string, version: string | null) =>
            change(`version ${String(version)}`, withVersion(version, true)),
          resetVersion: () => change('reset version', withVersion(current.version.detected, false)),
        },
      },
    ],
  });
  const fixture = TestBed.createComponent(RequestDetailPage);
  fixture.componentRef.setInput('collectionId', 'c-1');
  fixture.componentRef.setInput('requestId', 'r-restore');
  await fixture.whenStable();
  const page = fixture.nativeElement as HTMLElement;

  const text = (selector: string) => page.querySelector(selector)?.textContent.trim() ?? '';
  const panel = () => text('[role="tabpanel"]').replace(/\s+/g, ' ');
  /** Each table row in the open tab, as its cells' text; a cell's parts joined by spaces. */
  const rows = () =>
    Array.from(page.querySelectorAll('[role="tabpanel"] tbody tr'), (row) =>
      Array.from(row.querySelectorAll('td'), (cell) =>
        Array.from(cell.querySelectorAll('code, .tag'), (part) => part.textContent.trim())
          .concat(cell.classList.contains('description') ? [cell.textContent.trim()] : [])
          .join(' '),
      ),
    );
  /** Clicks the button whose accessible name (its aria-label, else its text) starts with this. */
  const click = async (label: string) => {
    const target = Array.from(page.querySelectorAll<HTMLElement>('button')).find((button) =>
      accessibleName(button).startsWith(label),
    );
    if (!target) throw new Error(`No button labelled "${label}"`);
    target.click();
    await fixture.whenStable();
  };
  const type = async (value: string) => {
    const input = page.querySelector<HTMLInputElement>('app-request-version-editor input');
    if (!input) throw new Error('The version editor is not open');
    input.value = value;
    input.dispatchEvent(new Event('input'));
    await fixture.whenStable();
  };
  const changes = TestBed.inject(CollectionChanges);
  return { fixture, page, text, panel, rows, click, type, saved, changes };
}

function accessibleName(element: HTMLElement): string {
  return element.getAttribute('aria-label') ?? element.textContent.trim();
}

describe('RequestDetailPage', () => {
  it('shows the overview: folders, name, method, URL and description', async () => {
    const { page, text } = await open();

    expect(text('.folders')).toBe('Orders / Archive');
    expect(text('h2')).toBe('Restore order');
    expect(text('.url')).toBe('POST{{baseUrl}}/orders/:orderId/restore?notify={{notify}}');
    expect(text('.description')).toBe('Undo a cancellation.');
    expect(text('.version-pill')).toBe('v2');
    const actions = Array.from(page.querySelectorAll<HTMLButtonElement>('.actions button'));
    expect(actions.map((button) => [accessibleName(button), button.disabled])).toEqual([
      ['Chat with this API', false],
      ['Run this API', true],
      ['Archive', false],
    ]);
  });

  it('opens the chat panel for this request and closes it again', async () => {
    const { page, click } = await open();
    const toggle = page.querySelector('.chat-toggle');

    await click('Chat with this API');
    expect(page.querySelector('app-request-chat .subtitle')?.textContent.trim()).toBe(
      'Restore order',
    );
    expect(toggle?.getAttribute('aria-pressed')).toBe('true');

    await click('Close chat');
    expect(page.querySelector('app-request-chat')).toBeNull();
    expect(toggle?.getAttribute('aria-pressed')).toBe('false');
  });

  it('shortens a long description until asked to show all of it', async () => {
    const { page, click } = await open({ ...restoreOrder, description: 'First line.\nSecond.' });
    const description = page.querySelector('.description');

    expect(description?.classList).toContain('clamped');
    await click('Show more');
    expect(description?.classList).not.toContain('clamped');
    await click('Show less');
    expect(description?.classList).toContain('clamped');
  });

  it('shows a short description in full, without a toggle', async () => {
    const { page } = await open();

    expect(page.querySelector('.description')?.classList).not.toContain('clamped');
    expect(page.textContent).not.toContain('Show more');
  });

  it('explains each placeholder in its tooltip', async () => {
    const { page } = await open();

    const placeholders = Array.from(page.querySelectorAll('.url .placeholder'));
    expect(placeholders.map((part) => part.getAttribute('title'))).toEqual([
      '{{baseUrl}} = “https://orders.shop.test”, from folder “Orders”',
      '{{notify}}: not defined in this collection. It is set by an environment, globals or a script.',
    ]);
    expect(placeholders[1].classList).toContain('undefined');
  });

  it('shows query parameters and path variables, marking only what the collection marks', async () => {
    const { page, rows } = await open();

    expect(rows()).toEqual([
      ['notify Optional', '{{notify}}', '(Optional) Email the customer'],
      ['orderId', '42', 'Order ID'],
    ]);
    expect(page.querySelectorAll('.tag.required')).toHaveLength(0);
  });

  it('shows headers as a table or as raw text', async () => {
    const { page, rows, click } = await open();

    await click('Headers');
    expect(rows()).toEqual([
      ['Content-Type', 'application/json', ''],
      ['X-Trace Disabled', 'on', ''],
    ]);

    await click('Raw');
    expect(page.querySelector('[role="tabpanel"] pre')?.textContent).toBe(
      'Content-Type: application/json\n// X-Trace: on',
    );
  });

  it('formats a JSON body and can show it as written', async () => {
    const { page, click } = await open();

    await click('Body');
    expect(page.querySelector('[role="tabpanel"] pre')?.textContent).toBe(
      '{\n  "reason": "mistake"\n}',
    );

    await click('Raw');
    expect(page.querySelector('[role="tabpanel"] pre')?.textContent).toBe('{"reason":"mistake"}');
  });

  it('says where inherited auth comes from and masks secrets until shown', async () => {
    const { panel, click, text } = await open();

    expect(text('#tab-auth')).toBe('Auth inherited');
    await click('Auth');
    expect(panel()).toContain('Basic auth · Inherited from folder “Orders”.');
    expect(panel()).toContain('admin');
    expect(panel()).not.toContain('s3cret-value');

    await click('Show');
    expect(panel()).toContain('s3cret-value');
  });

  it('lists scripts in run order with where each is set', async () => {
    const { page, click } = await open();

    await click('Scripts');

    expect(
      Array.from(page.querySelectorAll('.script-source'), (source) => source.textContent.trim()),
    ).toEqual(['From the collection “Shop API”', 'From folder “Orders”', 'From this request']);
  });

  it('shows saved examples with formatted bodies', async () => {
    const { page, click } = await open();

    await click('Examples');

    expect(page.querySelector('summary')?.textContent.replace(/\s+/g, ' ').trim()).toBe(
      '200 OK Restored',
    );
    expect(page.querySelector('.example pre')?.textContent).toBe('{\n  "id": 42\n}');
  });

  it('lists the variables used and those defined, marking overridden ones', async () => {
    const { rows, click } = await open();

    await click('Variables');

    expect(rows()).toEqual([
      // Used by this request
      ['baseUrl', 'https://orders.shop.test', 'From folder “Orders”'],
      [
        'notify not defined here',
        '',
        'Not defined in this collection: set by an environment, globals or a script',
      ],
      // Defined in the collection
      ['baseUrl overridden', 'https://api.shop.test', 'From the collection “Shop API”'],
      ['baseUrl', 'https://orders.shop.test', 'From folder “Orders”'],
    ]);
  });

  it('moves between tabs with the arrow keys', async () => {
    const { fixture, page, text } = await open();

    page
      .querySelector('[role="tab"]')
      ?.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft', bubbles: true }));
    await fixture.whenStable();

    expect(text('[aria-selected="true"]')).toBe('Variables 2');
  });

  it('explains a request with no body, auth or examples', async () => {
    const { panel, click } = await open({
      ...restoreOrder,
      body: null,
      auth: { auth: null, scope: null },
      examples: [],
    });

    await click('Body');
    expect(panel()).toBe('This request has no body.');
    await click('Auth');
    expect(panel()).toBe('No auth is set on this request, its folders or the collection.');
    await click('Examples');
    expect(panel()).toBe('No saved examples.');
  });

  it('shows an error when the request cannot be loaded', async () => {
    const { page } = await open('missing');

    expect(page.textContent).toContain('This request does not exist in the collection.');
  });

  describe('version', () => {
    it('explains where the version comes from in a panel opened from the version pill', async () => {
      const { page, click, text } = await open();
      expect(page.querySelector('app-request-version-editor')).toBeNull();

      await click('Version v2');

      expect(text('app-request-version-editor .value')).toBe('v2');
      expect(text('app-request-version-editor .explanation')).toBe(
        'Detected v2 from the URL path segment “v2”.',
      );

      await click('Close version details');
      expect(page.querySelector('app-request-version-editor')).toBeNull();
    });

    it('can be corrected, which the collection page hears about', async () => {
      const { click, type, saved, text, changes } = await open();

      await click('Version');
      await click('Change');
      await type(' V3 ');
      await click('Save');

      expect(saved).toEqual(['version V3']);
      expect(text('.version-pill')).toBe('V3');
      expect(text('app-request-version-editor .value')).toBe('V3');
      expect(text('app-request-version-editor .explanation')).toBe(
        'Set by you. Detected v2 from the URL path segment “v2”.',
      );
      expect(changes.count()).toBe(1);

      await click('Use detected version');
      expect(saved).toEqual(['version V3', 'reset version']);
      expect(text('app-request-version-editor .value')).toBe('v2');
    });

    it('can be marked as unknown', async () => {
      const { click, saved, text } = await open();

      await click('Version');
      await click('Change');
      await click('Mark as unknown');

      expect(saved).toEqual(['version null']);
      expect(text('app-request-version-editor .value')).toBe('Unknown');
      expect(text('.version-pill')).toBe('No version');
    });

    it('refuses labels the backend would reject', async () => {
      const { page, click, type, text } = await open();

      await click('Version');
      await click('Change');
      await type('v 2!');

      const save = Array.from(page.querySelectorAll('button')).find(
        (button) => button.textContent.trim() === 'Save',
      );
      expect(save?.disabled).toBe(true);
      expect(text('.hint')).toContain('letters, digits, dots, dashes or underscores');
    });

    it('shows why a change could not be saved', async () => {
      const { click, page } = await open(restoreOrder, { failSaves: true });

      await click('Version');
      await click('Change');
      await click('Mark as unknown');

      expect(page.textContent).toContain('The change could not be saved');
      expect(page.textContent).toContain('The version is not valid.');
    });
  });

  describe('archive', () => {
    it('archives the request, shows that it is archived and can restore it', async () => {
      const { page, click, saved, text, changes } = await open();

      await click('Archive');

      expect(saved).toEqual(['archive']);
      expect(text('.archived')).toContain('Archived');
      expect(text('.archived')).toContain('hidden from browsing and search');
      expect(page.querySelector('.actions [aria-label="Archive"]')).toBeNull();
      expect(changes.count()).toBe(1);

      await click('Restore');

      expect(saved).toEqual(['archive', 'restore']);
      expect(page.querySelector('.archived')).toBeNull();
      expect(changes.count()).toBe(2);
    });
  });
});
