import { HttpErrorResponse } from '@angular/common/http';

/** An API failure reduced to what the UI shows the user. */
export interface ApiError {
  message: string;
  /** The backend's error code, such as "rate_limited". */
  code?: string;
  requestId?: string;
  /** Specific problems, such as "item[0].request: must be an object". */
  details?: string[];
}

interface ErrorDetail {
  location?: unknown;
  message?: unknown;
}

/** The backend's error response body. */
export interface ErrorResponseBody {
  error: { code: string; message: string; details?: unknown; request_id?: string };
}

export function isErrorResponseBody(body: unknown): body is ErrorResponseBody {
  if (typeof body !== 'object' || body === null || !('error' in body)) return false;
  const { error } = body;
  return typeof error === 'object' && error !== null && 'message' in error;
}

export function toApiError(error: unknown): ApiError {
  // Angular resources may wrap the original error; the HTTP details are then in `cause`.
  if (error instanceof Error && error.cause instanceof HttpErrorResponse) {
    return toApiError(error.cause);
  }
  if (!(error instanceof HttpErrorResponse)) {
    return { message: 'Something went wrong. Please try again.' };
  }
  if (error.status === 0) {
    return { message: 'Cannot reach the backend. Check that it is running.' };
  }
  const body = parseBody(error.error);
  if (isErrorResponseBody(body)) {
    return fromErrorBody(body);
  }
  return { message: `The backend responded with HTTP ${String(error.status)}.` };
}

/** The error JSON the backend sends, as the UI shows it. Also used for streamed errors. */
export function fromErrorBody(body: ErrorResponseBody): ApiError {
  const { code, message, details, request_id: requestId } = body.error;
  const detailLines = formatDetails(details);
  return {
    message,
    code,
    ...(requestId ? { requestId } : {}),
    ...(detailLines.length > 0 ? { details: detailLines } : {}),
  };
}

/** Requests that ask for text, such as a streamed chat answer, get their error JSON as text. */
function parseBody(body: unknown): unknown {
  if (typeof body !== 'string') return body;
  try {
    return JSON.parse(body);
  } catch {
    return null;
  }
}

/** Turns `[{location, message}]` into readable lines, skipping entries without a message. */
function formatDetails(details: unknown): string[] {
  if (!Array.isArray(details)) return [];
  return details.flatMap((detail: ErrorDetail) => {
    if (typeof detail !== 'object' || typeof detail.message !== 'string') return [];
    return typeof detail.location === 'string'
      ? [`${detail.location}: ${detail.message}`]
      : [detail.message];
  });
}
