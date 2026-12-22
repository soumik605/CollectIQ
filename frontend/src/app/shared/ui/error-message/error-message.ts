import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';

@Component({
  selector: 'app-error-message',
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <div class="error" role="alert">
      <p class="title">{{ title() }}</p>
      <p>{{ message() }}</p>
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

    .request-id {
      font-size: 0.85rem;
      color: var(--color-text-muted);
    }
  `,
})
export class ErrorMessage {
  readonly title = input('Something went wrong');
  readonly message = input.required<string>();
  /** Shown so a user can quote it, and it can be found in the backend logs. */
  readonly requestId = input<string>();
  readonly canRetry = input(true);
  readonly retry = output();
}
