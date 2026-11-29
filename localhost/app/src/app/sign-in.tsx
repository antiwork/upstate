import { useRef, useState, type ComponentRef, type ReactNode } from 'react';
import { Image, KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, TextInput, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { Button } from '../components/Button';
import { useAccount, type Account } from '../lib/account';
import { passkeyProblem, passkeysWork } from '../lib/passkey';
import { radius, rounded, type, useTheme, useWide } from '../lib/theme';

/** One narrow column in the middle, clear of the keyboard. */
function Shell({ children }: { children: ReactNode }) {
  const theme = useTheme();
  const wide = useWide();
  const insets = useSafeAreaInsets();
  return (
    <KeyboardAvoidingView style={[styles.fill, { backgroundColor: theme.ground }]} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <ScrollView keyboardShouldPersistTaps="handled" contentContainerStyle={[styles.column, { paddingTop: insets.top + (wide ? 96 : 48), paddingBottom: insets.bottom + 40 }]}>
        <Image source={require('../../assets/mark.png')} style={styles.mark} accessibilityLabel="Localhost" />
        {children}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

/** Sign in or create an account: with a passkey where the browser has them, or an email and a password. */
export default function SignIn() {
  const theme = useTheme();
  const { signIn, join, enter, signInWithPasskey, addPasskey } = useAccount();
  const [joining, setJoining] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState<'' | 'password' | 'passkey'>('');
  const [problem, setProblem] = useState('');
  const [joined, setJoined] = useState<Account | null>(null); // a new account, offered a passkey before it goes in
  const second = useRef<ComponentRef<typeof TextInput>>(null);

  const run = async (what: 'password' | 'passkey', work: () => Promise<unknown>) => {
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

  const submit = () => {
    const address = email.trim();
    if (!address || !password || busy) return;
    run('password', async () => {
      if (!joining) return signIn(address, password);
      const account = await join(address, password);
      if (passkeysWork) setJoined(account);
      else enter(account);
    });
  };

  const said = problem ? <Text style={[type.subhead, { color: theme.warn }]}>{problem}</Text> : null;

  if (joined) {
    return (
      <Shell>
        <View style={styles.head}>
          <Text accessibilityRole="header" style={[type.largeTitle, { color: theme.label }]}>
            Add a passkey
          </Text>
          <Text style={[type.body, { color: theme.secondary }]}>Next time, sign in with your face or fingerprint instead of a password.</Text>
        </View>
        <Button kind="filled" icon="finger-print" title="Add a passkey" busy={busy === 'passkey'} onPress={() => run('passkey', async () => enter(await addPasskey()))} />
        <Button kind="plain" title="Not now" disabled={Boolean(busy)} onPress={() => enter(joined)} />
        {said}
      </Shell>
    );
  }

  const passkey = passkeysWork && !joining;
  return (
    <Shell>
      <Text accessibilityRole="header" style={[type.largeTitle, styles.head, { color: theme.label }]}>
        {joining ? 'Create account' : 'Sign in'}
      </Text>
      {passkey && (
        <>
          <Button kind="filled" icon="finger-print" title="Sign in with a passkey" busy={busy === 'passkey'} disabled={busy === 'password'} onPress={() => run('passkey', signInWithPasskey)} />
          <View style={styles.or}>
            <View style={[styles.rule, { backgroundColor: theme.separator }]} />
            <Text style={[type.footnote, { color: theme.tertiary }]}>or</Text>
            <View style={[styles.rule, { backgroundColor: theme.separator }]} />
          </View>
        </>
      )}
      <View style={styles.fields}>
        <View style={[styles.field, rounded(radius.control), { backgroundColor: theme.fill }]}>
          <TextInput
            value={email}
            onChangeText={setEmail}
            placeholder="Email"
            placeholderTextColor={theme.tertiary}
            accessibilityLabel="Email"
            autoComplete="email"
            textContentType="username"
            keyboardType="email-address"
            inputMode="email"
            autoCapitalize="none"
            autoCorrect={false}
            returnKeyType="next"
            submitBehavior="submit"
            onSubmitEditing={() => second.current?.focus()}
            style={[type.body, styles.input, { color: theme.label }]}
          />
        </View>
        <View style={[styles.field, rounded(radius.control), { backgroundColor: theme.fill }]}>
          <TextInput
            ref={second}
            value={password}
            onChangeText={setPassword}
            placeholder="Password"
            placeholderTextColor={theme.tertiary}
            accessibilityLabel="Password"
            secureTextEntry
            autoComplete={joining ? 'new-password' : 'current-password'}
            textContentType={joining ? 'newPassword' : 'password'}
            autoCapitalize="none"
            autoCorrect={false}
            returnKeyType="go"
            onSubmitEditing={submit}
            style={[type.body, styles.input, { color: theme.label }]}
          />
        </View>
        {joining && <Text style={[type.footnote, styles.hint, { color: theme.secondary }]}>8 characters or more</Text>}
      </View>
      <Button
        kind={passkey ? 'quiet' : 'filled'}
        title={joining ? 'Create account' : 'Sign in'}
        busy={busy === 'password'}
        disabled={!email.trim() || !password || busy === 'passkey'}
        onPress={submit}
      />
      {said}
      <Button
        kind="plain"
        title={joining ? 'Have an account? Sign in' : 'New here? Create an account'}
        disabled={Boolean(busy)}
        onPress={() => {
          setJoining(!joining);
          setProblem('');
        }}
      />
    </Shell>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  column: { width: '100%', maxWidth: 400, alignSelf: 'center', paddingHorizontal: 24, gap: 16 },
  mark: { width: 64, height: 64, borderRadius: 15, marginBottom: 8 },
  head: { gap: 8, marginBottom: 8 },
  or: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  rule: { flex: 1, height: StyleSheet.hairlineWidth },
  fields: { gap: 10 },
  field: { height: 46, paddingHorizontal: 14, justifyContent: 'center' },
  input: { lineHeight: undefined, paddingVertical: 0, height: 46 },
  hint: { paddingHorizontal: 4 },
});
