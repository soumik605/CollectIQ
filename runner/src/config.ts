/** Runner settings, read from environment variables (the root .env file in development). */

export const LOG_LEVELS = ['fatal', 'error', 'warn', 'info', 'debug', 'trace'] as const;
export type LogLevel = (typeof LOG_LEVELS)[number];

export interface RunnerConfig {
  host: string;
  port: number;
  logLevel: LogLevel;
}

const DEFAULTS: RunnerConfig = { host: '127.0.0.1', port: 4000, logLevel: 'info' };

function parsePort(value: string | undefined): number {
  if (value === undefined || value === '') return DEFAULTS.port;
  const port = Number(value);
  if (!Number.isInteger(port) || port < 1 || port > 65535) {
    throw new Error(`RUNNER_PORT must be a whole number from 1 to 65535, got "${value}".`);
  }
  return port;
}

function parseLogLevel(value: string | undefined): LogLevel {
  if (value === undefined || value === '') return DEFAULTS.logLevel;
  const level = LOG_LEVELS.find((candidate) => candidate === value.toLowerCase());
  if (level === undefined) {
    throw new Error(`RUNNER_LOG_LEVEL must be one of ${LOG_LEVELS.join(', ')}, got "${value}".`);
  }
  return level;
}

export function loadConfig(env: NodeJS.ProcessEnv = process.env): RunnerConfig {
  return {
    host: env.RUNNER_HOST ?? DEFAULTS.host,
    port: parsePort(env.RUNNER_PORT),
    logLevel: parseLogLevel(env.RUNNER_LOG_LEVEL),
  };
}
