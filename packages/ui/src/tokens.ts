export type ThemeName = 'light' | 'dark';

export interface VerdictColor {
  text: string;
  soft?: string;
}

export interface ThemeColors {
  background: string;
  panel: string;
  border: string;
  text: string;
  textMuted: string;
  accent: string;
  onAccent: string;
  /** Solo para barras, indicadores y rellenos con etiqueta o valor; nunca para texto. */
  partialFill: string;
  verdict: {
    supports: VerdictColor;
    partiallySupports: VerdictColor;
    doesNotSupport: VerdictColor;
    contradicts: VerdictColor;
    inconclusive: VerdictColor;
  };
}

export const colors: Record<ThemeName, ThemeColors> = {
  light: {
    background: '#F7F5F0',
    panel: '#EEEAE0',
    border: '#D3CDBE',
    text: '#16140F',
    textMuted: '#5C5649',
    accent: '#B83A0A',
    onAccent: '#FFFFFF',
    partialFill: '#B07312',
    verdict: {
      supports: { text: '#1D4E89', soft: '#DCE6F3' },
      partiallySupports: { text: '#8A4E00', soft: '#F6E3BE' },
      doesNotSupport: { text: '#B4471B' },
      contradicts: { text: '#8E1B3A' },
      inconclusive: { text: '#6B6556' },
    },
  },
  dark: {
    background: '#14130F',
    panel: '#1D1B16',
    border: '#3A362C',
    text: '#F2EEE4',
    textMuted: '#B3AC9B',
    accent: '#F2783C',
    onAccent: '#14130F',
    partialFill: '#F0B24A',
    verdict: {
      supports: { text: '#8DB8F2', soft: '#1E2E45' },
      partiallySupports: { text: '#F0B24A', soft: '#3E2E10' },
      doesNotSupport: { text: '#F2895C' },
      contradicts: { text: '#F08AA6' },
      inconclusive: { text: '#B3AC9B' },
    },
  },
};

export const fonts = {
  reading: "'Newsreader Variable', Georgia, serif",
  interface: "'Inter Tight Variable', system-ui, sans-serif",
} as const;
