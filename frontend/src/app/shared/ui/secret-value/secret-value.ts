import { ChangeDetectionStrategy, Component, computed, input, signal } from '@angular/core';

import { isOnlyPlaceholders } from '../variable-text/placeholders';
import { VariableText } from '../variable-text/variable-text';

/**
 * A value that may be a secret, such as a password or token. A secret is masked until the user
 * chooses to show it; a value that is only `{{placeholders}}` reveals nothing and is never masked.
 */
@Component({
  selector: 'app-secret-value',
  imports: [VariableText],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (masked()) {
      <span class="mask" aria-label="Hidden value">••••••••</span>
      <button type="button" class="link" (click)="revealed.set(true)">Show</button>
    } @else {
      <app-variable-text [text]="value()" />
      @if (revealed()) {
        <button type="button" class="link" (click)="revealed.set(false)">Hide</button>
      }
    }
  `,
  styles: `
    :host {
      display: inline;
    }

    .mask {
      letter-spacing: 0.1em;
      color: var(--color-text-muted);
    }

    .link {
      margin-left: var(--space-2);
      padding: 0;
      border: none;
      background: none;
      color: var(--color-primary);
      font-size: 0.8rem;
      font-family: system-ui, sans-serif;
    }
  `,
})
export class SecretValue {
  readonly value = input.required<string>();
  readonly secret = input(false);

  protected readonly revealed = signal(false);
  protected readonly masked = computed(
    () =>
      this.secret() && !this.revealed() && this.value() !== '' && !isOnlyPlaceholders(this.value()),
  );
}
