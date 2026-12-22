import {
  ChangeDetectionStrategy,
  Component,
  computed,
  DestroyRef,
  inject,
  signal,
} from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';

import { environment } from '../../../environments/environment';
import { type ApiError, toApiError } from '../../core/api/api-error';
import type { CollectionImportResult } from '../../core/collections/collection.models';
import { CollectionListChanges } from '../../core/collections/collection-list-changes';
import { CollectionsService } from '../../core/collections/collections.service';
import { ErrorMessage } from '../../shared/ui/error-message/error-message';

export type ImportMode = 'file' | 'paste';

const BYTES_PER_MB = 1024 * 1024;

/** Returns why a chosen file cannot be imported, or undefined when it can be uploaded. */
export function checkFile(file: File, maxSizeMb: number): string | undefined {
  if (!file.name.toLowerCase().endsWith('.json')) {
    return 'Choose a .json file exported from Postman.';
  }
  if (file.size === 0) {
    return 'The file is empty.';
  }
  if (file.size > maxSizeMb * BYTES_PER_MB) {
    return `The file is larger than the ${String(maxSizeMb)} MB import limit.`;
  }
  return undefined;
}

/** Returns why pasted text cannot be imported, or undefined when it can be sent. */
export function checkText(text: string, maxSizeMb: number): string | undefined {
  if (new Blob([text]).size > maxSizeMb * BYTES_PER_MB) {
    return `The pasted JSON is larger than the ${String(maxSizeMb)} MB import limit.`;
  }
  return undefined;
}

@Component({
  selector: 'app-import-page',
  imports: [ErrorMessage, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './import-page.html',
  styleUrl: './import-page.scss',
})
export class ImportPage {
  private readonly collectionsService = inject(CollectionsService);
  private readonly listChanges = inject(CollectionListChanges);
  private readonly destroyRef = inject(DestroyRef);

  protected readonly maxSizeMb = environment.maxUploadSizeMb;

  protected readonly mode = signal<ImportMode>('file');
  protected readonly file = signal<File | undefined>(undefined);
  protected readonly text = signal('');
  protected readonly dragging = signal(false);
  protected readonly submitting = signal(false);
  protected readonly error = signal<ApiError | undefined>(undefined);
  protected readonly result = signal<CollectionImportResult | undefined>(undefined);

  /** A problem found before sending anything, shown under the input. */
  protected readonly inputProblem = computed(() => {
    if (this.mode() === 'paste') return checkText(this.text(), this.maxSizeMb);
    const file = this.file();
    return file ? checkFile(file, this.maxSizeMb) : undefined;
  });

  protected readonly canImport = computed(() => {
    if (this.submitting() || this.inputProblem()) return false;
    return this.mode() === 'file' ? this.file() !== undefined : this.text().trim() !== '';
  });

  protected selectMode(mode: ImportMode): void {
    this.mode.set(mode);
    this.error.set(undefined);
  }

  protected onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    this.chooseFile(input.files?.[0]);
    // Clear the input so choosing the same file again still triggers a change.
    input.value = '';
  }

  protected onDragOver(event: DragEvent): void {
    event.preventDefault();
    this.dragging.set(true);
  }

  protected onDrop(event: DragEvent): void {
    event.preventDefault();
    this.dragging.set(false);
    this.chooseFile(event.dataTransfer?.files[0]);
  }

  protected onTextInput(event: Event): void {
    this.text.set((event.target as HTMLTextAreaElement).value);
    this.error.set(undefined);
  }

  protected clearText(): void {
    this.text.set('');
    this.error.set(undefined);
  }

  protected submit(): void {
    if (!this.canImport()) return;

    const file = this.file();
    const request =
      this.mode() === 'file' && file
        ? this.collectionsService.importFile(file)
        : this.collectionsService.importText(this.text());

    this.submitting.set(true);
    this.error.set(undefined);
    request.pipe(takeUntilDestroyed(this.destroyRef)).subscribe({
      next: (result) => {
        this.result.set(result);
        this.listChanges.notify();
        this.submitting.set(false);
      },
      error: (error: unknown) => {
        this.error.set(toApiError(error));
        this.submitting.set(false);
      },
    });
  }

  protected importAnother(): void {
    this.result.set(undefined);
    this.file.set(undefined);
    this.text.set('');
    this.error.set(undefined);
  }

  private chooseFile(file: File | undefined): void {
    this.file.set(file);
    this.error.set(undefined);
  }
}
