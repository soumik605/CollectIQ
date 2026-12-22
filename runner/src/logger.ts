import type { FastifyServerOptions } from 'fastify';

import type { LogLevel } from './config.ts';

type LoggerOptions = Exclude<FastifyServerOptions['logger'], boolean | undefined>;
type LogStream = NonNullable<LoggerOptions['stream']>;

export const REDACTED = '[REDACTED]';

// Log fields that must never be written in clear text.
const REDACTED_PATHS = [
  'req.headers.authorization',
  'req.headers.cookie',
  'req.headers["x-api-key"]',
  '*.password',
  '*.token',
  '*.apiKey',
  '*.api_key',
  '*.secret',
  '*.authorization',
];

/** JSON logs shaped like the backend's: ISO timestamp, level name, "event" and request_id. */
export function buildLoggerOptions(level: LogLevel, stream?: LogStream): LoggerOptions {
  return {
    level,
    messageKey: 'event',
    base: { service: 'runner' },
    timestamp: () => `,"timestamp":"${new Date().toISOString()}"`,
    formatters: { level: (label) => ({ level: label }) },
    redact: { paths: REDACTED_PATHS, censor: REDACTED },
    ...(stream ? { stream } : {}),
  };
}
