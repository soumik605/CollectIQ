import { ChangeDetectionStrategy, Component, computed, input, output, signal } from '@angular/core';

import type { RequestVersion } from '../../core/collections/collection.models';
import { VERSION_LABEL, versionExplanation } from './request-detail';

/** The request's version, why it has it, and a way to correct it or mark it unknown. */
@Component({
  selector: 'app-request-version-editor',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <span class="label">Version</span>
    @if (editing()) {
      <form (submit)="save($event)">
        <input
          aria-label="Version"
          placeholder="v2"
          maxlength="32"
          [value]="draft()"
          (input)="onInput($event)"
        />
        <button type="submit" class="primary" [disabled]="!draftIsValid() || busy()">Save</button>
        <button type="button" [disabled]="busy()" (click)="markUnknown()">Mark as unknown</button>
        <button type="button" (click)="editing.set(false)">Cancel</button>
      </form>
      @if (draft().trim() !== '' && !draftIsValid()) {
        <p class="hint">Use letters, digits, dots, dashes or underscores, such as v2 or beta.</p>
      }
    } @else {
      <strong class="value">{{ version().value ?? 'Unknown' }}</strong>
      <span class="explanation">{{ explanation() }}</span>
      <button type="button" class="link" [disabled]="busy()" (click)="startEditing()">
        Change
      </button>
      @if (version().assigned) {
        <button type="button" class="link" [disabled]="busy()" (click)="useDetected.emit()">
          Use detected version
        </button>
      }
    }
  `,
  styles: `
    :host {
      display: flex;
      flex-wrap: wrap;
      align-items: baseline;
      gap: var(--space-2);
      margin-top: var(--space-3);
      font-size: 0.875rem;
    }

    .label {
      color: var(--color-text-muted);
    }

    .value {
      font-family: var(--font-mono);
    }

    .explanation {
      color: var(--color-text-muted);
    }

    form {
      display: flex;
      flex-wrap: wrap;
      gap: var(--space-2);
    }

    input {
      width: 8rem;
      padding: var(--space-1) var(--space-2);
      border: 1px solid var(--color-border);
      border-radius: var(--radius);
      font: inherit;
      font-family: var(--font-mono);
    }

    form button {
      padding: var(--space-1) var(--space-3);
    }

    button.link {
      padding: 0;
      border: none;
      background: none;
      color: var(--color-primary);
    }

    .hint {
      flex-basis: 100%;
      margin: 0;
      color: var(--color-danger);
      font-size: 0.8rem;
    }
  `,
})
export class RequestVersionEditor {
  readonly version = input.required<RequestVersion>();
  /** A change is being saved. */
  readonly busy = input(false);

  /** A new label, or null for "unknown". */
  readonly assign = output<string | null>();
  /** Go back to the detected version. */
  readonly useDetected = output();

  protected readonly editing = signal(false);
  protected readonly draft = signal('');
  protected readonly draftIsValid = computed(() => VERSION_LABEL.test(this.draft().trim()));
  protected readonly explanation = computed(() => versionExplanation(this.version()));

  protected startEditing(): void {
    this.draft.set(this.version().value ?? '');
    this.editing.set(true);
  }

  protected onInput(event: Event): void {
    this.draft.set((event.target as HTMLInputElement).value);
  }

  protected save(event: Event): void {
    event.preventDefault();
    if (!this.draftIsValid()) return;
    this.assign.emit(this.draft().trim());
    this.editing.set(false);
  }

  protected markUnknown(): void {
    this.assign.emit(null);
    this.editing.set(false);
  }
}
