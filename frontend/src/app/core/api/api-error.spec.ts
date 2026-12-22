import { HttpErrorResponse } from '@angular/common/http';
import { describe, expect, it } from 'vitest';

import { toApiError } from './api-error';

describe('toApiError', () => {
  it('uses the message and request ID from the backend error format', () => {
    const error = new HttpErrorResponse({
      status: 404,
      error: { error: { code: 'not_found', message: 'No such API.', request_id: 'req-9' } },
    });

    expect(toApiError(error)).toEqual({
      message: 'No such API.',
      code: 'not_found',
      requestId: 'req-9',
    });
  });

  it('turns error details into readable lines', () => {
    const error = new HttpErrorResponse({
      status: 422,
      error: {
        error: {
          code: 'invalid_collection',
          message: 'The collection does not match the Postman v2.1 format.',
          details: [
            { location: 'item[0].request', message: 'must be an object or a string' },
            { message: 'line 3, column 16' },
            { location: 'ignored without a message' },
          ],
        },
      },
    });

    expect(toApiError(error).details).toEqual([
      'item[0].request: must be an object or a string',
      'line 3, column 16',
    ]);
  });

  it('explains a network failure', () => {
    const error = new HttpErrorResponse({ status: 0 });

    expect(toApiError(error).message).toContain('Cannot reach the backend');
  });

  it('reads error JSON that arrived as text', () => {
    const body = JSON.stringify({ error: { code: 'rate_limited', message: 'Busy.' } });
    const error = new HttpErrorResponse({ status: 429, error: body });

    expect(toApiError(error)).toEqual({ message: 'Busy.', code: 'rate_limited' });
  });

  it('falls back to the status code for unexpected bodies', () => {
    const error = new HttpErrorResponse({ status: 502, error: '<html>Bad gateway</html>' });

    expect(toApiError(error)).toEqual({ message: 'The backend responded with HTTP 502.' });
  });

  it('unwraps an HTTP error carried as the cause of another error', () => {
    const cause = new HttpErrorResponse({ status: 0 });

    expect(toApiError(new Error('wrapped', { cause })).message).toContain('Cannot reach');
  });

  it('gives a generic message for anything else', () => {
    expect(toApiError(new Error('boom')).message).toBe('Something went wrong. Please try again.');
  });
});
