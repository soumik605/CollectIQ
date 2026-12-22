import { HttpErrorResponse, provideHttpClient } from '@angular/common/http';
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { firstValueFrom } from 'rxjs';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';

import { API_BASE_URL } from '../api/api-config';
import type { ReadinessResponse } from './health.models';
import { HealthService } from './health.service';

const READY_URL = 'http://api.test/api/v1/health/ready';

const notReady: ReadinessResponse = {
  status: 'not_ready',
  checks: {
    database: { status: 'down', message: 'Database is not reachable.' },
    runner: { status: 'up', latency_ms: 3 },
  },
};

describe('HealthService', () => {
  let service: HealthService;
  let http: HttpTestingController;

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        provideHttpClient(),
        provideHttpClientTesting(),
        { provide: API_BASE_URL, useValue: 'http://api.test/api/v1' },
      ],
    });
    service = TestBed.inject(HealthService);
    http = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    http.verify();
  });

  it('returns the readiness report', async () => {
    const ready: ReadinessResponse = {
      status: 'ready',
      checks: { database: { status: 'up' }, runner: { status: 'up' } },
    };
    const result = firstValueFrom(service.getReadiness());

    http.expectOne(READY_URL).flush(ready);

    expect(await result).toEqual(ready);
  });

  it('treats a 503 with a report as data, not an error', async () => {
    const result = firstValueFrom(service.getReadiness());

    http.expectOne(READY_URL).flush(notReady, { status: 503, statusText: 'Service Unavailable' });

    expect(await result).toEqual(notReady);
  });

  it('fails when the backend cannot be reached', async () => {
    const result = firstValueFrom(service.getReadiness());

    http.expectOne(READY_URL).error(new ProgressEvent('error'));

    await expect(result).rejects.toBeInstanceOf(HttpErrorResponse);
  });
});
