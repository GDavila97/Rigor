import { readFileSync } from 'node:fs';

import { describe, expect, it } from 'vitest';

import { colors, type DecisionColor, fonts, type ThemeName } from './tokens';

const css = readFileSync(new URL('./tokens.css', import.meta.url), 'utf8');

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
  const { decision, ...base } = colors[theme];
  const declared = new Map(Object.entries(base).map(([name, value]) => [kebab(name), value]));
  for (const [name, { text, soft }] of Object.entries<DecisionColor>(decision)) {
    declared.set(`decision-${kebab(name)}`, text);
    if (soft) declared.set(`decision-${kebab(name)}-soft`, soft);
  }
  return declared;
}

describe('design tokens', () => {
  it.each(['light', 'dark'] as const)(
    'keeps CSS and TypeScript in step in the %s theme',
    (theme) => {
      expect(cssColors(theme)).toEqual(objectColors(theme));
    },
  );

  it('declares the same font stacks', () => {
    expect(css).toContain(`--font-reading: ${fonts.reading};`);
    expect(css).toContain(`--font-interface: ${fonts.interface};`);
  });
});
