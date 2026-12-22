import Fastify, {
  LogController,
  type FastifyError,
  type FastifyInstance,
  type FastifyServerOptions,
} from 'fastify';

import type { RunnerConfig } from './config.ts';
import { errorCodeFor, errorResponse } from './errors.ts';
import { buildLoggerOptions } from './logger.ts';
import { REQUEST_ID_HEADER, resolveRequestId } from './request-id.ts';
import { healthRoutes } from './routes/health.routes.ts';

type LogStream = NonNullable<Parameters<typeof buildLoggerOptions>[1]>;

export interface BuildAppOptions {
  /** Where logs go. Defaults to stdout; tests pass their own stream to read the logs. */
  logStream?: LogStream;
}

export function buildApp(config: RunnerConfig, options: BuildAppOptions = {}): FastifyInstance {
  const serverOptions: FastifyServerOptions = {
    logger: buildLoggerOptions(config.logLevel, options.logStream),
    // Always call genReqId so incoming IDs are validated, not trusted blindly.
    requestIdHeader: false,
    genReqId: (request) => resolveRequestId(request.headers[REQUEST_ID_HEADER]),
    // Same field name as the backend's logs, so one request can be followed across both.
    logController: new LogController({ requestIdLogLabel: 'request_id' }),
  };
  const app = Fastify(serverOptions);

  app.addHook('onSend', async (request, reply) => {
    void reply.header(REQUEST_ID_HEADER, request.id);
  });

  app.setNotFoundHandler(async (request, reply) => {
    return reply
      .status(404)
      .send(
        errorResponse('not_found', `Route ${request.method} ${request.url} not found.`, request.id),
      );
  });

  app.setErrorHandler<FastifyError>(async (error, request, reply) => {
    const isClientError = error.statusCode !== undefined && error.statusCode < 500;
    const statusCode = isClientError ? (error.statusCode ?? 400) : 500;
    if (isClientError) {
      return reply
        .status(statusCode)
        .send(errorResponse(errorCodeFor(statusCode), error.message, request.id));
    }
    request.log.error({ err: error }, 'unhandled_error');
    // Never return internal details for server errors; they are in the logs.
    return reply
      .status(500)
      .send(errorResponse('internal_error', 'An unexpected error occurred.', request.id));
  });

  void app.register(healthRoutes);
  return app;
}
