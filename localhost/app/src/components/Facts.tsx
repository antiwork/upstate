import { Ionicons } from '@expo/vector-icons';
import { StyleSheet, Text, View } from 'react-native';

import { type, useTheme } from '../lib/theme';

/** Prices are never guessed: the rates of the nights of this stay when the host's calendar states them, else the lowest
 * price the host states, or none. Fees and taxes are on the host's site, behind "Book direct". */
export function Price({ from, total, nights, stacked = false }: { from?: number | null; total?: number | null; nights?: number; stacked?: boolean }) {
  const theme = useTheme();
  const amount =
    total != null && nights ? `$${Math.round(total)} for ${nights === 1 ? '1 night' : `${nights} nights`}` : from == null ? 'No listed price' : `From $${Math.round(from)}`;
  return (
    <View>
      <Text style={[type.headline, stacked && styles.amount, { color: theme.label }]}>{amount}</Text>
      {total != null && nights ? <Text style={[type.footnote, { color: theme.secondary }]}>Before fees and taxes</Text> : null}
    </View>
  );
}

/** One fact of a house: an icon, the fact, and under it what the fact is. */
export function Fact({ icon, value, label }: { icon: keyof typeof Ionicons.glyphMap; value: string; label: string }) {
  const theme = useTheme();
  return (
    <View style={styles.fact}>
      <Ionicons name={icon} size={24} color={theme.label} style={styles.icon} />
      <View style={styles.words}>
        <Text style={[type.headline, { color: theme.label }]}>{value}</Text>
        <Text style={[type.subhead, { color: theme.secondary }]}>{label}</Text>
      </View>
    </View>
  );
}

/** The hairline between two parts of a page. */
export function Rule() {
  const theme = useTheme();
  return <View style={[styles.rule, { backgroundColor: theme.separator }]} />;
}

const styles = StyleSheet.create({
  amount: { fontSize: 17 },
  fact: { flexDirection: 'row', alignItems: 'center', gap: 16 },
  icon: { width: 28, textAlign: 'center' },
  words: { flex: 1, minWidth: 0, gap: 1 },
  rule: { height: StyleSheet.hairlineWidth },
});
