import { HttpClient, HttpErrorResponse } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { catchError, type Observable, of, throwError } from 'rxjs';

import { API_BASE_URL } from '../api/api-config';
import type { ReadinessResponse } from './health.models';

/** The backend answers 503 when not ready, but the body is still a full readiness report. */
function isNotReadyReport(error: unknown): error is HttpErrorResponse {
  return (
    error instanceof HttpErrorResponse &&
    error.status === 503 &&
    typeof error.error === 'object' &&
    error.error !== null &&
    'checks' in error.error
  );
}

@Injectable({ providedIn: 'root' })
export class HealthService {
  private readonly http = inject(HttpClient);
  private readonly baseUrl = inject(API_BASE_URL);

  /** Readiness of the backend and its dependencies. Errors only when no report can be read. */
  getReadiness(): Observable<ReadinessResponse> {
    return this.http
      .get<ReadinessResponse>(`${this.baseUrl}/health/ready`)
      .pipe(
        catchError((error: unknown) =>
          isNotReadyReport(error) ? of(error.error as ReadinessResponse) : throwError(() => error),
        ),
      );
  }
}
