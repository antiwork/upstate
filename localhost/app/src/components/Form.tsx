// The parts of the screens of someone signed out: a narrow column under the mark, its fields, and the work of its
// buttons.
import { useState, type ComponentRef, type ReactNode, type Ref } from 'react';
import { Image, KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, TextInput, View, type TextInputProps } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { passkeyProblem } from '../lib/passkey';
import { radius, rounded, type, useTheme, useWide } from '../lib/theme';
import { NAME } from '../lib/name';

/** One narrow column in the middle, clear of the keyboard, under the mark. */
export function Shell({ children }: { children: ReactNode }) {
  const theme = useTheme();
  const wide = useWide();
  const insets = useSafeAreaInsets();
  return (
    <KeyboardAvoidingView style={[styles.fill, { backgroundColor: theme.ground }]} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={[styles.column, { paddingTop: insets.top + (wide ? 96 : 48), paddingBottom: insets.bottom + 40 }]}>
        <Mark />
        {children}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

export function Mark() {
  return <Image source={require('../../assets/mark.png')} style={styles.mark} accessibilityLabel={NAME} />;
}

// What each field is, for the keyboard and for the passwords the phone keeps.
const kinds = {
  email: { placeholder: 'Email', autoComplete: 'email', textContentType: 'username', keyboardType: 'email-address', inputMode: 'email' },
  password: { placeholder: 'Password', secureTextEntry: true, autoComplete: 'current-password', textContentType: 'password' },
  'new-password': { placeholder: 'Password', secureTextEntry: true, autoComplete: 'new-password', textContentType: 'newPassword' },
} satisfies Record<string, TextInputProps>;

/** A field of a form, on the cream of the icon. */
export function Field({ kind, ref, ...props }: Omit<TextInputProps, 'style'> & { kind: keyof typeof kinds; ref?: Ref<ComponentRef<typeof TextInput>> }) {
  const theme = useTheme();
  const shown = kinds[kind];
  return (
    <View style={[styles.field, rounded(radius.control), { backgroundColor: theme.fill }]}>
      <TextInput
        ref={ref}
        {...shown}
        accessibilityLabel={shown.placeholder}
        placeholderTextColor={theme.tertiary}
        autoCapitalize="none"
        autoCorrect={false}
        {...props}
        style={[type.body, styles.input, { color: theme.label }]}
      />
    </View>
  );
}

/** What went wrong, in words, or nothing. */
export function Said({ problem }: { problem: string }) {
  const theme = useTheme();
  return problem ? <Text style={[type.subhead, { color: theme.warn }]}>{problem}</Text> : null;
}

/** The work of the buttons of a screen: which one runs, so the others wait, and what went wrong. */
export function useWork<T extends string>() {
  const [busy, setBusy] = useState<T | ''>('');
  const [problem, setProblem] = useState('');
  const run = async (what: T, work: () => Promise<unknown>) => {
    setBusy(what);
    setProblem('');
    try {
      await work();
    } catch (e) {
      setProblem(passkeyProblem(e));
    } finally {
      setBusy('');
    }
  };
  return { busy, problem, setProblem, run };
}

export const form = StyleSheet.create({
  head: { gap: 8, marginBottom: 8 },
  fields: { gap: 10 },
  hint: { paddingHorizontal: 4 },
});

const styles = StyleSheet.create({
  fill: { flex: 1 },
  column: { width: '100%', maxWidth: 400, alignSelf: 'center', paddingHorizontal: 24, gap: 16 },
  mark: { width: 64, height: 64, borderRadius: 15, marginBottom: 8 },
  field: { height: 46, paddingHorizontal: 14, justifyContent: 'center' },
  input: { lineHeight: undefined, paddingVertical: 0, height: 46 },
});
