import { router } from 'expo-router';
import { useRef, useState, type ComponentRef } from 'react';
import { StyleSheet, Text, TextInput, View } from 'react-native';

import { Button } from '../components/Button';
import { Field, form, Said, Shell, useWork } from '../components/Form';
import { useAccount } from '../lib/account';
import { passkeysWork } from '../lib/passkey';
import { type, useTheme } from '../lib/theme';

/** Sign in: with a passkey where the browser has them, or an email and a password. Making an account takes an invite. */
export default function SignIn() {
  const theme = useTheme();
  const { signIn, signInWithPasskey } = useAccount();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const { busy, problem, run } = useWork<'password' | 'passkey'>();
  const second = useRef<ComponentRef<typeof TextInput>>(null);

  const submit = () => {
    const address = email.trim();
    if (!address || !password || busy) return;
    run('password', () => signIn(address, password));
  };

  return (
    <Shell>
      <Text accessibilityRole="header" style={[type.largeTitle, form.head, { color: theme.label }]}>
        Sign in
      </Text>
      {passkeysWork && (
        <>
          <Button kind="filled" icon="finger-print" title="Sign in with a passkey" busy={busy === 'passkey'} disabled={busy === 'password'} onPress={() => run('passkey', signInWithPasskey)} />
          <View style={styles.or}>
            <View style={[styles.rule, { backgroundColor: theme.separator }]} />
            <Text style={[type.footnote, { color: theme.tertiary }]}>or</Text>
            <View style={[styles.rule, { backgroundColor: theme.separator }]} />
          </View>
        </>
      )}
      <View style={form.fields}>
        <Field kind="email" value={email} onChangeText={setEmail} returnKeyType="next" submitBehavior="submit" onSubmitEditing={() => second.current?.focus()} />
        <Field kind="password" ref={second} value={password} onChangeText={setPassword} returnKeyType="go" onSubmitEditing={submit} />
      </View>
      <Button kind={passkeysWork ? 'quiet' : 'filled'} title="Sign in" busy={busy === 'password'} disabled={!email.trim() || !password || busy === 'passkey'} onPress={submit} />
      <Said problem={problem} />
      <Button
        kind="plain"
        title="No account? Join the waitlist"
        disabled={Boolean(busy)}
        onPress={() => (router.canGoBack() ? router.back() : router.replace('/welcome'))}
      />
    </Shell>
  );
}

const styles = StyleSheet.create({
  or: { flexDirection: 'row', alignItems: 'center', gap: 12 },
  rule: { flex: 1, height: StyleSheet.hairlineWidth },
});
