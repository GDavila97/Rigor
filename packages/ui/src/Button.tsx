import type { ComponentProps } from 'react';

interface ButtonProps extends Omit<ComponentProps<'button'>, 'className'> {
  variant?: 'primary' | 'secondary';
}

/** Toda acción de Rigor usa esta forma; el texto subrayado nunca es una acción. */
export function Button({ variant = 'secondary', type = 'button', ...props }: ButtonProps) {
  return <button {...props} type={type} className="rigor-button" data-variant={variant} />;
}
