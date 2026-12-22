import { STATUS_CODES } from 'node:http';

/** Same shape as the backend's error responses. */
export interface ErrorResponse {
  error: { code: string; message: string; request_id: string };
}

export function errorCodeFor(statusCode: number): string {
  const phrase = STATUS_CODES[statusCode];
  return phrase ? phrase.toLowerCase().replaceAll(/[^a-z0-9]+/g, '_') : 'http_error';
}

export function errorResponse(code: string, message: string, requestId: string): ErrorResponse {
  return { error: { code, message, request_id: requestId } };
}
