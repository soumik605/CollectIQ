import { describe, expect, it } from 'vitest';

import { loadConfig } from '../src/config.ts';

describe('loadConfig', () => {
  it('uses defaults when nothing is set', () => {
    expect(loadConfig({})).toEqual({ host: '127.0.0.1', port: 4000, logLevel: 'info' });
  });

  it('reads values from the environment', () => {
    const config = loadConfig({
      RUNNER_HOST: '0.0.0.0',
      RUNNER_PORT: '5050',
      RUNNER_LOG_LEVEL: 'DEBUG',
    });

    expect(config).toEqual({ host: '0.0.0.0', port: 5050, logLevel: 'debug' });
  });

  it.each(['abc', '0', '70000', '12.5'])('rejects the invalid port "%s"', (port) => {
    expect(() => loadConfig({ RUNNER_PORT: port })).toThrow(/RUNNER_PORT/);
  });

  it('rejects an unknown log level', () => {
    expect(() => loadConfig({ RUNNER_LOG_LEVEL: 'loud' })).toThrow(/RUNNER_LOG_LEVEL/);
  });
});
