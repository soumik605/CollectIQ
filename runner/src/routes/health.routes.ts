import type { FastifyPluginCallback } from 'fastify';

import { getLiveness, type Liveness } from '../services/health.service.ts';

const livenessSchema = {
  response: {
    200: {
      type: 'object',
      required: ['status', 'service', 'uptime_seconds'],
      properties: {
        status: { type: 'string' },
        service: { type: 'string' },
        uptime_seconds: { type: 'number' },
      },
    },
  },
};

export const healthRoutes: FastifyPluginCallback = (app, _options, done) => {
  app.get('/health/live', { schema: livenessSchema }, (): Liveness => getLiveness());
  done();
};
