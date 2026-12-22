import { HttpErrorResponse } from '@angular/common/http';

/** An API failure reduced to what the UI shows the user. */
export interface ApiError {
  message: string;
  requestId?: string;
  /** Specific problems, such as "item[0].request: must be an object". */
  details?: string[];
}

interface ErrorDetail {
  location?: unknown;
  message?: unknown;
}

/** The backend's error response body. */
interface ErrorResponseBody {
  error: { code: string; message: string; details?: unknown; request_id?: string };
}

function isErrorResponseBody(body: unknown): body is ErrorResponseBody {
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
  if (isErrorResponseBody(error.error)) {
    const { message, details, request_id: requestId } = error.error.error;
    const detailLines = formatDetails(details);
    return {
      message,
      ...(requestId ? { requestId } : {}),
      ...(detailLines.length > 0 ? { details: detailLines } : {}),
    };
  }
  return { message: `The backend responded with HTTP ${String(error.status)}.` };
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
