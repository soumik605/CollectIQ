import { DatePipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { rxResource } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';

import { toApiError } from '../../core/api/api-error';
import { CollectionsService } from '../../core/collections/collections.service';
import { ErrorMessage } from '../../shared/ui/error-message/error-message';
import { LoadingIndicator } from '../../shared/ui/loading-indicator/loading-indicator';

@Component({
  selector: 'app-collections-page',
  imports: [DatePipe, ErrorMessage, LoadingIndicator, RouterLink],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './collections-page.html',
  styleUrl: './collections-page.scss',
})
export class CollectionsPage {
  private readonly collectionsService = inject(CollectionsService);

  protected readonly collections = rxResource({ stream: () => this.collectionsService.list() });

  protected readonly error = computed(() => {
    const error = this.collections.error();
    return error ? toApiError(error) : undefined;
  });
}
