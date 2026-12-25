import type { ComponentProps } from 'react';

interface ButtonProps extends Omit<ComponentProps<'button'>, 'className'> {
  variant?: 'primary' | 'secondary';
}

/** Every action in Rigor uses this shape; underlined text is never an action. */
export function Button({ variant = 'secondary', type = 'button', ...props }: ButtonProps) {
  return <button {...props} type={type} className="rigor-button" data-variant={variant} />;
}
