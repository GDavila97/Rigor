import '@rigor/ui/styles.css';

import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';

import { HomePage } from '../pages/home';
import { startMonitoring } from '../shared/monitoring';

const container = document.getElementById('root');
if (!container) throw new Error('Falta el elemento #root');

void startMonitoring(import.meta.env.VITE_SENTRY_DSN);

createRoot(container).render(
  <StrictMode>
    <HomePage />
  </StrictMode>,
);
