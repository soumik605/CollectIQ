import { HttpErrorResponse } from '@angular/common/http';
import { TestBed } from '@angular/core/testing';
import { type Observable, of, throwError } from 'rxjs';
import { describe, expect, it } from 'vitest';

import type { ReadinessResponse } from '../../core/health/health.models';
import { HealthService } from '../../core/health/health.service';
import { StatusPage, toStatusSnapshot } from './status-page';

async function renderWith(readiness: Observable<ReadinessResponse>): Promise<HTMLElement> {
  TestBed.configureTestingModule({
    providers: [{ provide: HealthService, useValue: { getReadiness: () => readiness } }],
  });
  const fixture = TestBed.createComponent(StatusPage);
  await fixture.whenStable();
  return fixture.nativeElement as HTMLElement;
}

describe('StatusPage', () => {
  it('shows backend, database and runner as up when everything is ready', async () => {
    const page = await renderWith(
      of({
        status: 'ready',
        checks: { database: { status: 'up', latency_ms: 4 }, runner: { status: 'up' } },
      }),
    );

    expect(page.textContent).toContain('CollectIQ is ready.');
    const services = Array.from(page.querySelectorAll('.service'), (item) => item.textContent);
    expect(services).toHaveLength(3);
    expect(services[0]).toContain('Backend API');
    expect(services[1]).toContain('4 ms');
    expect(page.querySelectorAll('.badge.down')).toHaveLength(0);
  });

  it('shows which dependency is down', async () => {
    const page = await renderWith(
      of({
        status: 'not_ready',
        checks: {
          database: { status: 'down', message: 'Database is not reachable.' },
          runner: { status: 'down', message: 'Runner is not reachable.' },
        },
      }),
    );

    expect(page.textContent).toContain('CollectIQ is not ready');
    expect(page.textContent).toContain('Database is not reachable.');
    expect(page.querySelectorAll('.badge.down')).toHaveLength(2);
  });

  it('shows an error when the backend cannot be reached', async () => {
    const page = await renderWith(throwError(() => new HttpErrorResponse({ status: 0 })));

    expect(page.querySelector('[role="alert"]')?.textContent).toContain('Cannot reach the backend');
  });
});

describe('toStatusSnapshot', () => {
  it('lists the backend as up because it answered', () => {
    const checkedAt = new Date('2026-01-01T00:00:00Z');
    const snapshot = toStatusSnapshot(
      { status: 'ready', checks: { database: { status: 'up' }, runner: { status: 'down' } } },
      checkedAt,
    );

    expect(snapshot.ready).toBe(true);
    expect(snapshot.checkedAt).toBe(checkedAt);
    expect(snapshot.services.map((service) => service.check.status)).toEqual(['up', 'up', 'down']);
  });
});
