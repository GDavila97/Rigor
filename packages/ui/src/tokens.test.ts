import { readFileSync } from 'node:fs';

import { describe, expect, it } from 'vitest';

import { colors, type VerdictColor, fonts, type ThemeName } from './tokens';

const MIN_TEXT_CONTRAST = 4.5;
const MIN_GRAPHIC_CONTRAST = 3;

const css = readStyles('tokens.css');

function readStyles(file: string) {
  return readFileSync(new URL(`./${file}`, import.meta.url), 'utf8');
}

function luminance(hex: string) {
  const [red = 0, green = 0, blue = 0] = [1, 3, 5].map((start) => {
    const channel = parseInt(hex.slice(start, start + 2), 16) / 255;
    return channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * red + 0.7152 * green + 0.0722 * blue;
}

function contrast(first: string, second: string) {
  const [darker = 0, lighter = 0] = [luminance(first), luminance(second)].sort((a, b) => a - b);
  return (lighter + 0.05) / (darker + 0.05);
}

function kebab(name: string) {
  return name.replace(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`);
}

function cssColors(theme: ThemeName) {
  const declared = new Map<string, string>();
  for (const match of css.matchAll(/--color-([\w-]+): light-dark\((#\w{6}), (#\w{6})\)/g)) {
    const [, name = '', light = '', dark = ''] = match;
    declared.set(name, (theme === 'light' ? light : dark).toUpperCase());
  }
  return declared;
}

function objectColors(theme: ThemeName) {
  const { verdict, ...base } = colors[theme];
  const declared = new Map(Object.entries(base).map(([name, value]) => [kebab(name), value]));
  for (const [name, { text, soft }] of Object.entries<VerdictColor>(verdict)) {
    declared.set(`verdict-${kebab(name)}`, text);
    if (soft) declared.set(`verdict-${kebab(name)}-soft`, soft);
  }
  return declared;
}

describe('tokens de diseño', () => {
  it.each(['light', 'dark'] as const)(
    'mantiene iguales el CSS y el objeto TypeScript en el tema %s',
    (theme) => {
      expect(cssColors(theme)).toEqual(objectColors(theme));
    },
  );

  it('declara las mismas tipografías', () => {
    expect(css).toContain(`--font-reading: ${fonts.reading};`);
    expect(css).toContain(`--font-interface: ${fonts.interface};`);
  });

  it('reserva partialFill para rellenos, porque no alcanza el contraste de texto en claro', () => {
    const { background, partialFill, verdict } = colors.light;
    expect(contrast(partialFill, background)).toBeLessThan(MIN_TEXT_CONTRAST);
    expect(contrast(verdict.partiallySupports.text, background)).toBeGreaterThan(MIN_TEXT_CONTRAST);
  });

  it.each(['light', 'dark'] as const)(
    'da a partialFill contraste de gráfico sobre el fondo y el panel en el tema %s',
    (theme) => {
      const { background, panel, partialFill } = colors[theme];

      expect(contrast(partialFill, background)).toBeGreaterThanOrEqual(MIN_GRAPHIC_CONTRAST);
      expect(contrast(partialFill, panel)).toBeGreaterThanOrEqual(MIN_GRAPHIC_CONTRAST);
    },
  );

  it('no usa partialFill como color de texto en los estilos compartidos', () => {
    const styles = ['base.css', 'button.css'].map((file) => readStyles(file)).join();

    expect(styles).not.toMatch(/(^|[\s;{])color:\s*var\(--color-partial-fill\)/);
  });
});
