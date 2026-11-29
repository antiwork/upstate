import { Ionicons } from '@expo/vector-icons';
import { useState } from 'react';
import { Alert, Platform, StyleSheet, Text, View } from 'react-native';

import { Button } from '../../components/Button';
import { Page, Section, Title } from '../../components/Page';
import { useAccount } from '../../lib/account';
import { passkeyProblem, passkeysWork } from '../../lib/passkey';
import { thisPhonesToken } from '../../lib/push';
import { useStore } from '../../lib/store';
import { radius, rounded, shadow, type, useTheme } from '../../lib/theme';

const day = (seconds: number) => new Date(seconds * 1000).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });

/** Yes or no, before a thing that cannot be undone: the browser's own question, or the phone's. */
function sure(title: string, message: string, action: string) {
  if (Platform.OS === 'web') return Promise.resolve(window.confirm(`${title}\n\n${message}`));
  return new Promise<boolean>((resolve) =>
    Alert.alert(
      title,
      message,
      [
        { text: 'Cancel', style: 'cancel', onPress: () => resolve(false) },
        { text: action, style: 'destructive', onPress: () => resolve(true) },
      ],
      { cancelable: true, onDismiss: () => resolve(false) },
    ),
  );
}

export default function AccountScreen() {
  const theme = useTheme();
  const { account, addPasskey, removePasskey, signOut, leave } = useAccount();
  const { dropPushToken } = useStore();
  const [busy, setBusy] = useState('');
  const [problem, setProblem] = useState('');
  if (!account) return null;

  const run = async (what: string, work: () => Promise<unknown>) => {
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

  return (
    <Page tab width={640}>
      <Title title="Account" note={account.email} />
      <Section title="Passkeys">
        {account.passkeys.length > 0 && (
          <View style={[styles.list, rounded(radius.card), shadow.card, { backgroundColor: theme.card }]}>
            {account.passkeys.map((key, i) => (
              <View key={key.id} style={[styles.row, i > 0 && { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: theme.separator }]}>
                <Ionicons name="key-outline" size={20} color={theme.secondary} />
                <View style={styles.rowText}>
                  <Text style={[type.headline, { color: theme.label }]}>Added {day(key.created)}</Text>
                  <Text style={[type.footnote, { color: theme.secondary }]}>{key.used ? `Used ${day(key.used)}` : 'Not used yet'}</Text>
                </View>
                <Button kind="plain" danger title="Remove" busy={busy === key.id} disabled={Boolean(busy)} onPress={() => run(key.id, () => removePasskey(key.id))} />
              </View>
            ))}
          </View>
        )}
        {passkeysWork ? (
          <Button icon="finger-print" title="Add a passkey" busy={busy === 'add'} disabled={Boolean(busy)} onPress={() => run('add', addPasskey)} />
        ) : (
          <Text style={[type.footnote, { color: theme.secondary }]}>Passkeys work in a browser for now.</Text>
        )}
      </Section>
      <View style={styles.end}>
        <Button
          title="Sign out"
          busy={busy === 'out'}
          disabled={Boolean(busy)}
          onPress={() =>
            run('out', async () => {
              await dropPushToken(thisPhonesToken());
              await signOut();
            })
          }
        />
        <Button
          kind="plain"
          danger
          title="Delete account"
          busy={busy === 'leave'}
          disabled={Boolean(busy)}
          onPress={async () => {
            if (!(await sure('Delete your account?', "This can't be undone.", 'Delete'))) return;
            run('leave', async () => {
              await dropPushToken(thisPhonesToken());
              await leave();
            });
          }}
        />
      </View>
      {problem ? <Text style={[type.subhead, { color: theme.warn }]}>{problem}</Text> : null}
    </Page>
  );
}

const styles = StyleSheet.create({
  list: { overflow: 'hidden' },
  row: { flexDirection: 'row', alignItems: 'center', gap: 14, paddingLeft: 18, paddingRight: 14, paddingVertical: 12 },
  rowText: { flex: 1, gap: 1 },
  end: { gap: 10, marginTop: 12 },
});
