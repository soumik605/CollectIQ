import type { FastifyInstance } from 'fastify';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';

import { buildApp } from '../src/app.ts';
import type { RunnerConfig } from '../src/config.ts';

const config: RunnerConfig = { host: '127.0.0.1', port: 0, logLevel: 'info' };

type LogLine = Record<string, unknown>;

describe('runner app', () => {
  let app: FastifyInstance;
  let logs: LogLine[];

  beforeEach(() => {
    logs = [];
    const logStream = { write: (line: string) => logs.push(JSON.parse(line) as LogLine) };
    app = buildApp(config, { logStream });
  });

  afterEach(async () => {
    await app.close();
  });

  it('answers the liveness check', async () => {
    const response = await app.inject({ method: 'GET', url: '/health/live' });

    expect(response.statusCode).toBe(200);
    expect(response.json()).toMatchObject({ status: 'ok', service: 'runner' });
    expect(typeof response.json<{ uptime_seconds: unknown }>().uptime_seconds).toBe('number');
  });

  it('reuses a valid incoming request ID in the response and the logs', async () => {
    const response = await app.inject({
      method: 'GET',
      url: '/health/live',
      headers: { 'x-request-id': 'trace-42' },
    });

    expect(response.headers['x-request-id']).toBe('trace-42');
    const requestLogs = logs.filter((line) => line.request_id === 'trace-42');
    expect(requestLogs.length).toBeGreaterThan(0);
    expect(requestLogs[0]).toMatchObject({ service: 'runner', level: 'info' });
    expect(typeof requestLogs[0]?.timestamp).toBe('string');
  });

  it('replaces an unsafe incoming request ID', async () => {
    const response = await app.inject({
      method: 'GET',
      url: '/health/live',
      headers: { 'x-request-id': 'bad id with spaces' },
    });

    expect(response.headers['x-request-id']).toMatch(/^[a-f0-9]{32}$/);
  });

  it('returns the standard error format for unknown routes', async () => {
    const response = await app.inject({
      method: 'GET',
      url: '/nope',
      headers: { 'x-request-id': 'req-1' },
    });

    expect(response.statusCode).toBe(404);
    expect(response.json()).toEqual({
      error: { code: 'not_found', message: 'Route GET /nope not found.', request_id: 'req-1' },
    });
  });

  it('hides internal details of unexpected errors', async () => {
    app.get('/boom', () => {
      throw new Error('secret internals');
    });

    const response = await app.inject({ method: 'GET', url: '/boom' });

    expect(response.statusCode).toBe(500);
    expect(response.json()).toMatchObject({
      error: { code: 'internal_error', message: 'An unexpected error occurred.' },
    });
    expect(response.body).not.toContain('secret internals');
    expect(logs.some((line) => line.event === 'unhandled_error')).toBe(true);
  });

  it('redacts secrets in logs', () => {
    app.log.info({ auth: { token: 'abc', password: 'hunter2' } }, 'calling_api');

    expect(logs.at(-1)).toMatchObject({
      event: 'calling_api',
      auth: { token: '[REDACTED]', password: '[REDACTED]' },
    });
  });
});
