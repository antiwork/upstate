import { Ionicons } from '@expo/vector-icons';
import { ActivityIndicator, StyleSheet, Text, type StyleProp, type ViewStyle } from 'react-native';

import { radius, rounded, shadow, type, useTheme } from '../lib/theme';
import { Tap } from './Tap';

type Props = {
  title: string;
  onPress: () => void;
  /** filled: the one thing a screen is for. quiet: a button beside it. plain: words alone, for a way out. */
  kind?: 'filled' | 'quiet' | 'plain';
  icon?: keyof typeof Ionicons.glyphMap;
  busy?: boolean; // its work runs: a spinner in place of the icon, and no second press
  disabled?: boolean;
  danger?: boolean; // it deletes
  style?: StyleProp<ViewStyle>;
};

export function Button({ title, onPress, kind = 'quiet', icon, busy = false, disabled = false, danger = false, style }: Props) {
  const theme = useTheme();
  const colour = kind === 'filled' ? theme.onTint : danger ? theme.warn : kind === 'plain' ? theme.tint : theme.label;
  const look =
    kind === 'filled'
      ? [styles.box, rounded(radius.control), shadow.button, { backgroundColor: theme.tint }]
      : kind === 'quiet'
        ? [styles.box, styles.quiet, rounded(radius.control), { borderColor: theme.separator, backgroundColor: theme.card }]
        : styles.plain;
  return (
    <Tap
      accessibilityRole="button"
      accessibilityLabel={title}
      accessibilityState={{ disabled: disabled || busy, busy }}
      disabled={disabled || busy}
      onPress={onPress}
      style={[look, disabled && styles.off, style]}>
      {busy ? <ActivityIndicator size="small" color={colour} /> : icon ? <Ionicons name={icon} size={19} color={colour} /> : null}
      <Text style={[type.headline, { color: colour }]} numberOfLines={1}>
        {title}
      </Text>
    </Tap>
  );
}

const styles = StyleSheet.create({
  box: { height: 48, paddingHorizontal: 20, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 8 },
  quiet: { borderWidth: 1 },
  plain: { minHeight: 44, paddingHorizontal: 4, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6 },
  off: { opacity: 0.45 },
});
