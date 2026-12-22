import { DatePipe } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  DestroyRef,
  inject,
  input,
  signal,
} from '@angular/core';
import { rxResource, takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';

import { type ApiError, toApiError } from '../../core/api/api-error';
import { CollectionChanges } from '../../core/collections/collection-changes';
import type { ArchivedRequest } from '../../core/collections/collection.models';
import { CollectionsService } from '../../core/collections/collections.service';
import { ErrorMessage } from '../../shared/ui/error-message/error-message';
import { LoadingIndicator } from '../../shared/ui/loading-indicator/loading-indicator';
import { MethodBadge } from '../../shared/ui/method-badge/method-badge';

/** The collection's archived requests, each of which can be opened or restored. */
@Component({
  selector: 'app-archived-requests',
  imports: [DatePipe, ErrorMessage, LoadingIndicator, MethodBadge, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  template: `
    <h2>Archived requests</h2>
    <p class="intro">
      Archived requests are hidden from browsing and search. Their definition is kept unchanged, and
      restoring one puts it back where it was.
    </p>

    @if (restoreError(); as error) {
      <app-error-message
        title="The request could not be restored"
        [message]="error.message"
        [requestId]="error.requestId"
        [canRetry]="false"
      />
    }

    @if (loadError(); as error) {
      <app-error-message
        title="Archived requests could not be loaded"
        [message]="error.message"
        [requestId]="error.requestId"
        (retry)="archived.reload()"
      />
    } @else if (archived.hasValue()) {
      @for (request of archived.value(); track request.id) {
        <div class="request">
          <app-method-badge [method]="request.method" />
          <div class="about">
            <a class="name" [routerLink]="['..', 'requests', request.id]">
              {{ request.name || '(unnamed request)' }}
            </a>
            <p class="meta">
              {{ request.folders.length > 0 ? request.folders.join(' / ') : 'Top level' }}
              @if (request.version) {
                · {{ request.version }}
              }
              · Archived {{ request.archived_at | date: 'medium' }}
            </p>
          </div>
          <button type="button" [disabled]="restoring() === request.id" (click)="restore(request)">
            {{ restoring() === request.id ? 'Restoring…' : 'Restore' }}
          </button>
        </div>
      } @empty {
        <div class="empty">
          <p class="empty-title">No archived requests</p>
          <p>Archive a request from its detail view to hide it from browsing.</p>
        </div>
      }
    } @else {
      <app-loading-indicator label="Loading archived requests…" />
    }
  `,
  styles: `
    :host {
      display: block;
      padding: var(--space-4);
    }

    h2 {
      margin: 0 0 var(--space-1);
      font-size: 1.25rem;
    }

    .intro {
      margin: 0 0 var(--space-4);
      color: var(--color-text-muted);
      font-size: 0.875rem;
    }

    .request {
      display: flex;
      align-items: center;
      gap: var(--space-3);
      padding: var(--space-2) 0;
      border-bottom: 1px solid var(--color-border);

      app-method-badge {
        flex: none;
        width: 3.75rem;
      }
    }

    .about {
      flex: 1;
      min-width: 0;
    }

    .name {
      color: var(--color-text);
      font-weight: 600;
      overflow-wrap: anywhere;
    }

    .meta {
      margin: 0;
      color: var(--color-text-muted);
      font-size: 0.8rem;
    }

    .empty {
      padding: var(--space-6) 0;
      color: var(--color-text-muted);
      text-align: center;
    }

    .empty-title {
      margin: 0;
      color: var(--color-text);
      font-weight: 600;
    }
  `,
})
export class ArchivedRequests {
  /** From the route; inherited from the collection route. */
  readonly collectionId = input.required<string>();

  private readonly collectionsService = inject(CollectionsService);
  private readonly changes = inject(CollectionChanges, { optional: true });
  private readonly destroyRef = inject(DestroyRef);

  protected readonly archived = rxResource({
    params: () => this.collectionId(),
    stream: ({ params }) => this.collectionsService.getArchived(params),
  });
  protected readonly loadError = computed(() => {
    const error = this.archived.error();
    return error ? toApiError(error) : undefined;
  });

  /** The ID of the request being restored. */
  protected readonly restoring = signal<string | null>(null);
  protected readonly restoreError = signal<ApiError | null>(null);

  protected restore(request: ArchivedRequest): void {
    this.restoring.set(request.id);
    this.restoreError.set(null);
    this.collectionsService
      .restoreRequest(this.collectionId(), request.id)
      .pipe(takeUntilDestroyed(this.destroyRef))
      .subscribe({
        next: () => {
          this.restoring.set(null);
          this.archived.update((list) => list?.filter((item) => item.id !== request.id));
          this.changes?.notify();
        },
        error: (error: unknown) => {
          this.restoring.set(null);
          this.restoreError.set(toApiError(error));
        },
      });
  }
}
