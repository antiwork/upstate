import { Ionicons } from '@expo/vector-icons';
import { StyleSheet, Text, View } from 'react-native';

import { type, useTheme } from '../lib/theme';

/** Dates and prices are never guessed: the lowest price the host states, or none, and the host's site for the dates. */
export function Price({ from, stacked = false }: { from?: number | null; stacked?: boolean }) {
  const theme = useTheme();
  const amount = from == null ? 'No listed price' : `From $${Math.round(from)}`;
  if (stacked) {
    return (
      <View>
        <Text style={[type.headline, styles.amount, { color: theme.label }]}>{amount}</Text>
        <Text style={[type.footnote, { color: theme.secondary }]}>Check dates on site</Text>
      </View>
    );
  }
  return (
    <Text style={[type.subhead, { color: theme.secondary }]}>
      <Text style={[type.headline, { color: theme.label }]}>{amount}</Text>
      {' · check dates on site'}
    </Text>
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
