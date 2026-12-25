import { Button } from '@rigor/ui';

import { useTheme } from './useTheme';

export function ThemeToggle() {
  const { theme, toggleTheme } = useTheme();

  return (
    <Button onClick={toggleTheme}>
      {theme === 'light' ? 'Cambiar a tema oscuro' : 'Cambiar a tema claro'}
    </Button>
  );
}
