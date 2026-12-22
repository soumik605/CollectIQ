import { HttpErrorResponse } from '@angular/common/http';
import { TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { type Observable, of, throwError } from 'rxjs';
import { describe, expect, it, vi } from 'vitest';

import type { CollectionImportResult } from '../../core/collections/collection.models';
import { CollectionsService } from '../../core/collections/collections.service';
import { checkFile, checkText, ImportPage } from './import-page';

const imported: CollectionImportResult = {
  id: '7d1c0f9e-5b1a-4f4e-9d38-0f6f1d2b8a11',
  name: 'Petstore',
  description: 'Sample API',
  postman_id: null,
  source: 'file',
  source_filename: 'petstore.json',
  request_count: 5,
  archived_count: 0,
  folder_count: 2,
  warnings: [],
  created_at: '2026-12-22T10:00:00Z',
};

function jsonFile(name: string, content = '{}'): File {
  return new File([content], name, { type: 'application/json' });
}

async function render(service: Partial<CollectionsService>) {
  TestBed.configureTestingModule({
    providers: [provideRouter([]), { provide: CollectionsService, useValue: service }],
  });
  const fixture = TestBed.createComponent(ImportPage);
  await fixture.whenStable();
  const page = fixture.nativeElement as HTMLElement;

  const button = (label: string): HTMLButtonElement => {
    const found = Array.from(page.querySelectorAll('button')).find(
      (element) => element.textContent.trim() === label,
    );
    if (!found) throw new Error(`No button labelled "${label}"`);
    return found;
  };
  const chooseFile = async (file: File) => {
    const input = page.querySelector<HTMLInputElement>('input[type=file]');
    if (!input) throw new Error('No file input');
    Object.defineProperty(input, 'files', { value: [file], configurable: true });
    input.dispatchEvent(new Event('change'));
    await fixture.whenStable();
  };
  const paste = async (text: string) => {
    button('Paste JSON').click();
    await fixture.whenStable();
    const textarea = page.querySelector('textarea');
    if (!textarea) throw new Error('No textarea');
    textarea.value = text;
    textarea.dispatchEvent(new Event('input'));
    await fixture.whenStable();
  };
  const settle = () => fixture.whenStable();

  return { page, button, chooseFile, paste, settle };
}

describe('checkFile', () => {
  it('accepts a JSON file within the limit', () => {
    expect(checkFile(jsonFile('export.JSON'), 1)).toBeUndefined();
  });

  it('rejects other file types, empty files and files over the limit', () => {
    expect(checkFile(jsonFile('notes.txt'), 1)).toContain('.json');
    expect(checkFile(jsonFile('empty.json', ''), 1)).toBe('The file is empty.');
    expect(checkFile(jsonFile('big.json', 'x'.repeat(1024 * 1024 + 1)), 1)).toContain('1 MB');
  });
});

describe('checkText', () => {
  it('measures the size in bytes, not characters', () => {
    const justOverInBytes = 'é'.repeat(512 * 1024 + 1);

    expect(checkText(justOverInBytes, 1)).toContain('1 MB');
    expect(checkText('{}', 1)).toBeUndefined();
  });
});

describe('ImportPage', () => {
  it('uploads the chosen file and shows a summary', async () => {
    const importFile = vi.fn(() => of(imported));
    const { page, button, chooseFile, settle } = await render({ importFile });

    expect(button('Import').disabled).toBe(true);
    await chooseFile(jsonFile('petstore.json'));
    button('Import').click();
    await settle();

    expect(importFile).toHaveBeenCalledOnce();
    expect(page.textContent).toContain('Collection imported');
    expect(page.textContent).toContain('Petstore');
    expect(page.querySelector('.facts')?.textContent).toContain('5');
    expect(page.querySelector('a.primary')?.getAttribute('href')).toBe(
      `/collections/${imported.id}`,
    );
  });

  it('does not upload a file that is not JSON', async () => {
    const importFile = vi.fn();
    const { page, button, chooseFile } = await render({ importFile });

    await chooseFile(jsonFile('notes.txt'));

    expect(page.querySelector('.problem')?.textContent).toContain('.json');
    expect(button('Import').disabled).toBe(true);
  });

  it('imports pasted JSON and can clear it', async () => {
    const importText = vi.fn(() =>
      of({ ...imported, source: 'paste' as const, source_filename: null }),
    );
    const { page, button, paste, settle } = await render({ importText });

    await paste('{"info": {}}');
    button('Clear').click();
    await settle();
    expect(page.querySelector('textarea')?.value).toBe('');
    expect(button('Import').disabled).toBe(true);

    await paste('{"info": {}}');
    button('Import').click();
    await settle();

    expect(importText).toHaveBeenCalledWith('{"info": {}}');
    expect(page.textContent).toContain('Pasted JSON');
  });

  it('shows warnings for an empty collection', async () => {
    const warning = 'The collection is empty: it has no folders or requests.';
    const importText = vi.fn(() => of({ ...imported, warnings: [warning] }));
    const { page, button, paste, settle } = await render({ importText });

    await paste('{}');
    button('Import').click();
    await settle();

    expect(page.querySelector('.warnings')?.textContent).toContain(warning);
  });

  it('shows the backend error with its details and keeps the input', async () => {
    const failure: Observable<CollectionImportResult> = throwError(
      () =>
        new HttpErrorResponse({
          status: 422,
          error: {
            error: {
              code: 'invalid_json',
              message: 'The JSON is malformed: Expecting value.',
              details: [{ location: 'line 3, column 16', message: 'Expecting value' }],
              request_id: 'req-1',
            },
          },
        }),
    );
    const { page, button, paste, settle } = await render({ importText: () => failure });

    await paste('{"info": ');
    button('Import').click();
    await settle();

    const alert = page.querySelector('app-error-message');
    expect(alert?.textContent).toContain('The JSON is malformed');
    expect(alert?.textContent).toContain('line 3, column 16: Expecting value');
    expect(alert?.textContent).toContain('req-1');
    expect(page.querySelector('textarea')?.value).toBe('{"info": ');
  });
});
