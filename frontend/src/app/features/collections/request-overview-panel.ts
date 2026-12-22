import { ChangeDetectionStrategy, Component, computed, inject, input } from '@angular/core';
import { rxResource } from '@angular/core/rxjs-interop';

import { toApiError } from '../../core/api/api-error';
import { CollectionsService } from '../../core/collections/collections.service';
import { ErrorMessage } from '../../shared/ui/error-message/error-message';
import { LoadingIndicator } from '../../shared/ui/loading-indicator/loading-indicator';
import { MethodBadge } from '../../shared/ui/method-badge/method-badge';

/** The selected request's overview, loaded from its own stored record. */
@Component({
  selector: 'app-request-overview-panel',
  imports: [ErrorMessage, LoadingIndicator, MethodBadge],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    @if (error(); as error) {
      <app-error-message
        title="The request could not be loaded"
        [message]="error.message"
        [requestId]="error.requestId"
        (retry)="overview.reload()"
      />
    } @else if (overview.hasValue()) {
      @let request = overview.value();
      <article>
        @if (request.folders.length > 0) {
          <p class="folders">{{ request.folders.join(' / ') }}</p>
        }
        <h2>
          <app-method-badge [method]="request.method" />
          <span>{{ request.name || '(unnamed request)' }}</span>
        </h2>
        @if (request.url) {
          <code class="url">{{ request.url }}</code>
        } @else {
          <p class="muted">This request has no URL.</p>
        }
        @if (request.description) {
          <p class="description">{{ request.description }}</p>
        } @else {
          <p class="muted">No description.</p>
        }
      </article>
    } @else {
      <app-loading-indicator label="Loading request…" />
    }
  `,
  styles: `
    :host {
      display: block;
      padding: var(--space-4);
    }

    .folders {
      margin: 0 0 var(--space-1);
      color: var(--color-text-muted);
      font-size: 0.85rem;
    }

    h2 {
      display: flex;
      align-items: baseline;
      gap: var(--space-2);
      margin: 0 0 var(--space-3);
      font-size: 1.25rem;
      overflow-wrap: anywhere;
    }

    .url {
      display: block;
      padding: var(--space-2) var(--space-3);
      border-radius: var(--radius);
      background: var(--color-bg);
      font-family: var(--font-mono);
      font-size: 0.85rem;
      overflow-wrap: anywhere;
    }

    .description {
      margin: var(--space-4) 0 0;
      white-space: pre-line;
    }

    .muted {
      margin: var(--space-4) 0 0;
      color: var(--color-text-muted);
    }
  `,
})
export class RequestOverviewPanel {
  /** From the route; the collection ID is inherited from the parent route. */
  readonly collectionId = input.required<string>();
  readonly requestId = input.required<string>();

  private readonly collectionsService = inject(CollectionsService);

  protected readonly overview = rxResource({
    params: () => ({ collectionId: this.collectionId(), requestId: this.requestId() }),
    stream: ({ params }) =>
      this.collectionsService.getRequest(params.collectionId, params.requestId),
  });

  protected readonly error = computed(() => {
    const error = this.overview.error();
    return error ? toApiError(error) : undefined;
  });
}
