import { cleanup, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { HomePage } from './HomePage';

function preferDarkTheme(matches: boolean) {
  vi.stubGlobal('matchMedia', () => ({ matches }));
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  delete document.documentElement.dataset.theme;
});

describe('HomePage', () => {
  it('switches between the light and dark themes', async () => {
    preferDarkTheme(false);
    const user = userEvent.setup();
    render(<HomePage />);
    const root = document.documentElement;

    expect(screen.getByRole('heading', { name: 'Rigor.' })).toBeDefined();
    expect(root.dataset.theme).toBe('light');

    await user.click(screen.getByRole('button', { name: 'Cambiar a tema oscuro' }));
    expect(root.dataset.theme).toBe('dark');

    await user.click(screen.getByRole('button', { name: 'Cambiar a tema claro' }));
    expect(root.dataset.theme).toBe('light');
  });

  it('starts with the theme of the system', () => {
    preferDarkTheme(true);
    render(<HomePage />);

    expect(document.documentElement.dataset.theme).toBe('dark');
  });
});
