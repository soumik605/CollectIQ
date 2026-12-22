import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';

@Component({
  selector: 'app-error-message',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="error" role="alert">
      <p class="title">{{ title() }}</p>
      <p>{{ message() }}</p>
      @if (details().length > 0) {
        <ul class="details">
          @for (detail of details(); track $index) {
            <li>{{ detail }}</li>
          }
        </ul>
      }
      @if (requestId(); as id) {
        <p class="request-id">
          Request ID: <code>{{ id }}</code>
        </p>
      }
      @if (canRetry()) {
        <button type="button" (click)="retry.emit()">Try again</button>
      }
    </div>
  `,
  styles: `
    .error {
      padding: var(--space-4);
      border: 1px solid var(--color-danger-border);
      border-radius: var(--radius);
      background: var(--color-danger-bg);
    }

    p {
      margin: 0 0 var(--space-2);
    }

    .title {
      font-weight: 600;
      color: var(--color-danger);
    }

    .details {
      margin: 0 0 var(--space-2);
      padding-left: var(--space-6);
      font-family: var(--font-mono);
      font-size: 0.85rem;
      overflow-wrap: anywhere;
    }

    .request-id {
      font-size: 0.85rem;
      color: var(--color-text-muted);
    }
  `,
})
export class ErrorMessage {
  readonly title = input('Something went wrong');
  readonly message = input.required<string>();
  readonly details = input<readonly string[]>([]);
  /** Shown so a user can quote it, and it can be found in the backend logs. */
  readonly requestId = input<string>();
  readonly canRetry = input(true);
  readonly retry = output();
}
