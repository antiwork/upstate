import { Ionicons } from '@expo/vector-icons';
import type { ReactNode } from 'react';
import { ActivityIndicator, Platform, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { useStore } from '../lib/store';
import { radius, rounded, type, useTheme, useWide } from '../lib/theme';

/**
 * A screen: one column that scrolls, with what went wrong on top. `tab` is a screen under the tab bar: it keeps
 * clear of the status bar above and of the bar below, which on an iPhone floats over the page.
 */
export function Page({ children, tab = false, width = 1080 }: { children: ReactNode; tab?: boolean; width?: number }) {
  const theme = useTheme();
  const wide = useWide();
  const insets = useSafeAreaInsets();
  const { loaded, problem } = useStore();
  const under = tab && Platform.OS === 'ios' ? insets.bottom + 72 : 0;
  return (
    <ScrollView
      style={{ backgroundColor: theme.ground }}
      contentContainerStyle={[
        styles.column,
        { maxWidth: width, paddingHorizontal: wide ? 32 : 16, paddingTop: (tab ? insets.top : 0) + (wide ? 28 : 12), paddingBottom: 40 + under },
      ]}>
      {problem ? (
        <View style={[styles.problem, rounded(radius.control), { backgroundColor: theme.card }]}>
          <Ionicons name="warning" size={18} color={theme.warn} />
          <Text style={[type.subhead, styles.problemText, { color: theme.label }]}>{problem}</Text>
        </View>
      ) : null}
      {loaded || problem ? children : <ActivityIndicator style={styles.wait} />}
    </ScrollView>
  );
}

/** The title of a screen, large, as the phone's own apps set it, with one line of facts under it. */
export function Title({ title, note }: { title: string; note?: string }) {
  const theme = useTheme();
  return (
    <View style={styles.title}>
      <Text accessibilityRole="header" style={[type.largeTitle, { color: theme.label }]}>
        {title}
      </Text>
      {note ? <Text style={[type.subhead, { color: theme.secondary }]}>{note}</Text> : null}
    </View>
  );
}

/** A part of a screen under a heading. */
export function Section({ title, children }: { title: string; children: ReactNode }) {
  const theme = useTheme();
  return (
    <View style={styles.section}>
      <Text accessibilityRole="header" style={[type.title3, { color: theme.label }]}>
        {title}
      </Text>
      {children}
    </View>
  );
}

/** Nothing to show: an icon and a label. No sentence explains the app. */
export function Empty({ icon, title }: { icon: keyof typeof Ionicons.glyphMap; title: string }) {
  const theme = useTheme();
  return (
    <View style={styles.empty}>
      <Ionicons name={icon} size={52} color={theme.tertiary} />
      <Text style={[type.title3, { color: theme.secondary }]}>{title}</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  column: { width: '100%', alignSelf: 'center', gap: 20 },
  problem: { flexDirection: 'row', alignItems: 'center', gap: 10, padding: 14 },
  problemText: { flex: 1 },
  wait: { marginTop: 140 },
  title: { gap: 2, paddingTop: 4 },
  section: { gap: 10 },
  empty: { alignItems: 'center', gap: 10, paddingTop: 140 },
});
