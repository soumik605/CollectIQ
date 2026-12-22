import { ChangeDetectionStrategy, Component, computed, input, output, signal } from '@angular/core';

import type { RequestVersion } from '../../core/collections/collection.models';
import { Icon } from '../../shared/ui/icon/icon';
import { VERSION_LABEL, versionExplanation } from './request-detail';

/** A small panel: the request's version, why it has it, and a way to correct it. */
@Component({
  selector: 'app-request-version-editor',
  imports: [Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="head">
      <p>
        <span class="label">Version</span>
        <strong class="value">{{ version().value ?? 'Unknown' }}</strong>
      </p>
      <button
        type="button"
        class="icon-button"
        aria-label="Close version details"
        (click)="closed.emit()"
      >
        <app-icon name="close" [size]="14" />
      </button>
    </div>
    <p class="explanation">{{ explanation() }}</p>

    @if (editing()) {
      <form (submit)="save($event)">
        <input
          type="text"
          aria-label="Version"
          placeholder="v2"
          maxlength="32"
          [value]="draft()"
          (input)="onInput($event)"
        />
        <button type="submit" class="primary" [disabled]="!draftIsValid() || busy()">Save</button>
        <button type="button" [disabled]="busy()" (click)="markUnknown()">Mark as unknown</button>
        <button type="button" class="link" (click)="editing.set(false)">Cancel</button>
      </form>
      @if (draft().trim() !== '' && !draftIsValid()) {
        <p class="hint">Use letters, digits, dots, dashes or underscores, such as v2 or beta.</p>
      }
    } @else {
      <div class="actions">
        <button type="button" [disabled]="busy()" (click)="startEditing()">Change</button>
        @if (version().assigned) {
          <button type="button" class="link" [disabled]="busy()" (click)="useDetected.emit()">
            Use detected version
          </button>
        }
      </div>
    }
  `,
  styles: `
    :host {
      display: block;
      max-width: 30rem;
      padding: var(--space-3);
      border: 1px solid var(--color-border);
      border-radius: var(--radius-lg);
      background: var(--color-surface);
      box-shadow: var(--shadow-md);
      font-size: 0.85rem;
      animation: fade-in var(--transition);
    }

    p {
      margin: 0;
    }

    .head {
      display: flex;
      align-items: center;
      justify-content: space-between;
    }

    .label {
      margin-right: var(--space-2);
      color: var(--color-text-muted);
    }

    .value {
      font-family: var(--font-mono);
    }

    .explanation {
      margin: var(--space-1) 0 var(--space-3);
      color: var(--color-text-muted);
    }

    form,
    .actions {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: var(--space-2);
    }

    input {
      width: 8rem;
      font-family: var(--font-mono);
    }

    button.link {
      padding: 0;
      border: none;
      background: none;
      color: var(--color-primary);
    }

    .hint {
      margin-top: var(--space-2);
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
  /** The user closed the panel. */
  readonly closed = output();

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
