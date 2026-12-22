import { DatePipe, DecimalPipe } from '@angular/common';
import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { rxResource } from '@angular/core/rxjs-interop';
import { map } from 'rxjs';

import { toApiError } from '../../core/api/api-error';
import type { DependencyCheck, ReadinessResponse } from '../../core/health/health.models';
import { HealthService } from '../../core/health/health.service';
import { ErrorMessage } from '../../shared/ui/error-message/error-message';
import { LoadingIndicator } from '../../shared/ui/loading-indicator/loading-indicator';

export interface ServiceStatus {
  name: string;
  description: string;
  check: DependencyCheck;
}

export interface StatusSnapshot {
  ready: boolean;
  services: ServiceStatus[];
  checkedAt: Date;
}

export function toStatusSnapshot(
  report: ReadinessResponse,
  checkedAt = new Date(),
): StatusSnapshot {
  return {
    ready: report.status === 'ready',
    services: [
      // The backend answered the readiness request, so it is up.
      { name: 'Backend API', description: 'FastAPI', check: { status: 'up' } },
      { name: 'Database', description: 'PostgreSQL', check: report.checks.database },
      { name: 'Runner', description: 'Request execution service', check: report.checks.runner },
    ],
    checkedAt,
  };
}

@Component({
  selector: 'app-status-page',
  imports: [DatePipe, DecimalPipe, ErrorMessage, LoadingIndicator],
  changeDetection: ChangeDetectionStrategy.OnPush,
  templateUrl: './status-page.html',
  styleUrl: './status-page.scss',
})
export class StatusPage {
  private readonly healthService = inject(HealthService);

  protected readonly status = rxResource({
    stream: () => this.healthService.getReadiness().pipe(map((report) => toStatusSnapshot(report))),
  });

  protected readonly error = computed(() => {
    const error = this.status.error();
    return error ? toApiError(error) : undefined;
  });

  protected refresh(): void {
    this.status.reload();
  }
}
