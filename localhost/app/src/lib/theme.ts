import { useColorScheme, useWindowDimensions, type TextStyle, type ViewStyle } from 'react-native';

// The three colours of the icon. The orange is the tint, the green says a thing is done, and the cream is the
// ground, pale enough that a white card stands off it by its shadow alone.
const light = {
  ground: '#FFF9EE',
  card: '#FFFFFF',
  label: '#221F1A',
  secondary: '#6E665A',
  tertiary: '#B2A999',
  separator: '#EDE5D5',
  edge: 'rgba(40,28,8,0.06)', // the hairline round a card, under its shadow
  fill: '#FBEFD6', // the cream of the icon: behind a quiet button, a field or a photo that has not arrived
  tint: '#C04D0D', // the orange of the icon
  onTint: '#FFFFFF',
  green: '#0B4527', // the green of the icon
  warn: '#A3271B',
};

const dark: typeof light = {
  ground: '#0F0D0B',
  card: '#1B1814',
  label: '#FBF1DF',
  secondary: '#A99C88',
  tertiary: '#6B6052',
  separator: '#2E2820',
  edge: 'rgba(255,255,255,0.07)',
  fill: '#27211A',
  tint: '#E4672A',
  onTint: '#FFFFFF',
  green: '#5FA57E',
  warn: '#FF8A7A',
};

export type Theme = typeof light;

export function useTheme(): Theme {
  return useColorScheme() === 'dark' ? dark : light;
}

/** Room for more than one column: a tablet, or a browser window. */
export function useWide() {
  return useWindowDimensions().width >= 900;
}

/** A colour at a part of its strength, for the ground of a chosen button or a badge. */
export const wash = (hex: string, alpha = 0.14) =>
  hex +
  Math.round(alpha * 255)
    .toString(16)
    .padStart(2, '0');

// The type of the system, a little tighter than its defaults. No family is named, so each phone uses its own.
export const type = {
  largeTitle: { fontSize: 32, lineHeight: 38, fontWeight: '700', letterSpacing: -0.3 },
  title1: { fontSize: 26, lineHeight: 31, fontWeight: '600', letterSpacing: -0.4 },
  title3: { fontSize: 20, lineHeight: 25, fontWeight: '600', letterSpacing: -0.3 },
  headline: { fontSize: 16, lineHeight: 21, fontWeight: '600', letterSpacing: -0.2 },
  body: { fontSize: 16, lineHeight: 24, fontWeight: '400', letterSpacing: -0.2 },
  subhead: { fontSize: 15, lineHeight: 20, fontWeight: '400', letterSpacing: -0.15 },
  footnote: { fontSize: 13, lineHeight: 18, fontWeight: '400' },
  caption: { fontSize: 12, lineHeight: 16, fontWeight: '600' },
} satisfies Record<string, TextStyle>;

export const radius = { card: 24, photo: 16, control: 12 };

/** The corners of the system: a curve that eases in, where the phone can draw one. */
export const rounded = (r: number): ViewStyle => ({ borderRadius: r, borderCurve: 'continuous' });

// Depth is two shadows at once: a tight one that seats a thing on the page and a wide soft one that lifts it.
export const shadow = {
  card: { boxShadow: '0 1px 2px rgba(40,28,8,0.05), 0 10px 30px rgba(40,28,8,0.10)' },
  float: { boxShadow: '0 1px 3px rgba(0,0,0,0.12), 0 6px 16px rgba(0,0,0,0.14)' },
  pill: { boxShadow: '0 1px 2px rgba(0,0,0,0.10), 0 2px 8px rgba(0,0,0,0.10)' },
  button: { boxShadow: '0 1px 2px rgba(120,45,5,0.20), 0 4px 12px rgba(192,77,13,0.22)' },
  bar: { boxShadow: '0 -1px 0 rgba(40,28,8,0.06), 0 -10px 30px rgba(40,28,8,0.07)' },
} satisfies Record<string, ViewStyle>;
