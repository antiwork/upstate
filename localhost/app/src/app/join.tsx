import { router, useLocalSearchParams } from 'expo-router';
import { useRef, useState, type ComponentRef } from 'react';
import { Text, TextInput, View } from 'react-native';

import { Button } from '../components/Button';
import { Field, form, Said, Shell, useWork } from '../components/Form';
import { useAccount, type Account } from '../lib/account';
import { passkeysWork } from '../lib/passkey';
import { type, useTheme } from '../lib/theme';
import { NAME } from '../lib/name';

/** Make an account with an invite, which comes as a link, /join?invite=<token>; then a passkey is offered. */
export default function Join() {
  const theme = useTheme();
  const { invite } = useLocalSearchParams<{ invite?: string }>();
  const { join, enter, addPasskey } = useAccount();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [joined, setJoined] = useState<Account | null>(null); // the new account, offered a passkey before it goes in
  const { busy, problem, run } = useWork<'password' | 'passkey'>();
  const second = useRef<ComponentRef<typeof TextInput>>(null);

  if (!invite) {
    return (
      <Shell>
        <View style={form.head}>
          <Text accessibilityRole="header" style={[type.largeTitle, { color: theme.label }]}>
            {NAME} is by invite
          </Text>
          <Text style={[type.body, { color: theme.secondary }]}>An invite comes as a link. Join the waitlist for one.</Text>
        </View>
        <Button kind="filled" title="Join the waitlist" onPress={() => router.replace('/welcome')} />
      </Shell>
    );
  }

  const submit = () => {
    const address = email.trim();
    if (!address || !password || busy) return;
    run('password', async () => {
      const account = await join(address, password, invite);
      if (passkeysWork) setJoined(account);
      else enter(account);
    });
  };

  if (joined) {
    return (
      <Shell>
        <View style={form.head}>
          <Text accessibilityRole="header" style={[type.largeTitle, { color: theme.label }]}>
            Add a passkey
          </Text>
          <Text style={[type.body, { color: theme.secondary }]}>Next time, sign in with your face or fingerprint instead of a password.</Text>
        </View>
        <Button kind="filled" icon="finger-print" title="Add a passkey" busy={busy === 'passkey'} onPress={() => run('passkey', async () => enter(await addPasskey()))} />
        <Button kind="plain" title="Not now" disabled={Boolean(busy)} onPress={() => enter(joined)} />
        <Said problem={problem} />
      </Shell>
    );
  }

  return (
    <Shell>
      <Text accessibilityRole="header" style={[type.largeTitle, form.head, { color: theme.label }]}>
        Create your account
      </Text>
      <View style={form.fields}>
        <Field kind="email" value={email} onChangeText={setEmail} returnKeyType="next" submitBehavior="submit" onSubmitEditing={() => second.current?.focus()} />
        <Field kind="new-password" ref={second} value={password} onChangeText={setPassword} returnKeyType="go" onSubmitEditing={submit} />
        <Text style={[type.footnote, form.hint, { color: theme.secondary }]}>8 characters or more</Text>
      </View>
      <Button kind="filled" title="Create account" busy={busy === 'password'} disabled={!email.trim() || !password} onPress={submit} />
      <Said problem={problem} />
      <Button kind="plain" title="Have an account? Sign in" disabled={Boolean(busy)} onPress={() => router.replace('/sign-in')} />
    </Shell>
  );
}
