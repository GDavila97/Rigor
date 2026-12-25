import type { BrowserOptions } from '@sentry/react';

import { stripContent } from './stripContent';

/** Sentry solo se carga cuando hay un DSN configurado. */
export async function startMonitoring(
  dsn: string | undefined,
  overrides: Pick<BrowserOptions, 'transport'> = {},
): Promise<boolean> {
  if (!dsn) return false;

  const { init, globalHandlersIntegration } = await import('@sentry/react');
  init({
    dsn,
    // Las integraciones por defecto registran clics, direcciones y la consola.
    defaultIntegrations: false,
    integrations: [globalHandlersIntegration()],
    maxBreadcrumbs: 0,
    beforeSend: stripContent,
    beforeSendLog: () => null,
    beforeSendMetric: () => null,
    ...overrides,
  });
  return true;
}
