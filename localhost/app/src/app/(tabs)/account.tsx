import { Ionicons } from '@expo/vector-icons';
import { useFocusEffect } from 'expo-router';
import { useCallback, useState } from 'react';
import { Alert, Linking, Platform, StyleSheet, Text, View } from 'react-native';

import { Button } from '../../components/Button';
import { Page, Section, Title } from '../../components/Page';
import { useAccount } from '../../lib/account';
import { site } from '../../lib/api';
import { passkeyProblem, passkeysWork } from '../../lib/passkey';
import { thisPhonesToken } from '../../lib/push';
import { useStore } from '../../lib/store';
import { radius, rounded, shadow, type, useTheme } from '../../lib/theme';
import { NAME } from '../../lib/name';

const code = Platform.select({ ios: 'Menlo', android: 'monospace', default: 'ui-monospace, SFMono-Regular, Menlo, monospace' });
const canCopy = Platform.OS === 'web' && typeof navigator !== 'undefined' && Boolean(navigator.clipboard);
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
  const { account, addPasskey, removePasskey, makeToken, removeToken, calendarUrl, removeCalendar, again, signOut, leave } = useAccount();
  const { dropPushToken } = useStore();
  const [busy, setBusy] = useState('');
  const [problem, setProblem] = useState('');
  const [made, setMade] = useState<{ id: string; token: string } | null>(null); // the token just made: the server gives it this once
  const [copied, setCopied] = useState(false);
  // Back from Google, in the browser or from it to the phone app: the account now says whether the calendar is connected.
  useFocusEffect(
    useCallback(() => {
      again().catch(() => {});
    }, [again]),
  );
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
      <Section title="Calendar">
        <Text style={[type.subhead, { color: theme.secondary }]}>
          Connect your Google Calendar and picks are for a weekend you are home. {NAME} reads when your events are, not what they are, and keeps only
          the weekends you are away.
        </Text>
        {account.calendar ? (
          <View style={[styles.list, rounded(radius.card), shadow.card, { backgroundColor: theme.card }]}>
            <View style={styles.row}>
              <Ionicons name="calendar-outline" size={20} color={theme.secondary} />
              <View style={styles.rowText}>
                <Text style={[type.headline, { color: theme.label }]}>Connected {day(account.calendar.created)}</Text>
                <Text style={[type.footnote, { color: theme.secondary }]}>{account.calendar.read ? `Read ${day(account.calendar.read)}` : 'Not read yet'}</Text>
              </View>
              <Button kind="plain" danger title="Remove" busy={busy === 'uncalendar'} disabled={Boolean(busy)} onPress={() => run('uncalendar', removeCalendar)} />
            </View>
          </View>
        ) : (
          <Button
            icon="calendar-outline"
            title="Connect Google Calendar"
            busy={busy === 'calendar'}
            disabled={Boolean(busy)}
            onPress={() =>
              run('calendar', async () => {
                const url = await calendarUrl();
                if (Platform.OS === 'web') window.location.assign(url);
                else await Linking.openURL(url);
              })
            }
          />
        )}
      </Section>
      <Section title="Agents">
        <Text style={[type.subhead, { color: theme.secondary }]}>
          Claude, or another agent that speaks MCP, can read your picks and ask for a stay. Give it this address and a token.
        </Text>
        <Text selectable style={[styles.code, { color: theme.label }]}>{`${site()}/mcp`}</Text>
        {made ? (
          <View style={[styles.made, rounded(radius.control), { backgroundColor: theme.fill }]}>
            <Text selectable style={[styles.code, { color: theme.label }]}>
              {made.token}
            </Text>
            <View style={styles.madeEnd}>
              <Text style={[type.footnote, styles.rowText, { color: theme.secondary }]}>You see it this once.</Text>
              {canCopy ? (
                <Button
                  kind="plain"
                  title={copied ? 'Copied' : 'Copy'}
                  onPress={() => navigator.clipboard.writeText(made.token).then(() => setCopied(true), () => setCopied(false))}
                />
              ) : null}
            </View>
          </View>
        ) : null}
        {account.tokens.length > 0 && (
          <View style={[styles.list, rounded(radius.card), shadow.card, { backgroundColor: theme.card }]}>
            {account.tokens.map((token, i) => (
              <View key={token.id} style={[styles.row, i > 0 && { borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: theme.separator }]}>
                <Ionicons name="link-outline" size={20} color={theme.secondary} />
                <View style={styles.rowText}>
                  <Text style={[type.headline, { color: theme.label }]}>Made {day(token.created)}</Text>
                  <Text style={[type.footnote, { color: theme.secondary }]}>{token.used ? `Used ${day(token.used)}` : 'Not used yet'}</Text>
                </View>
                <Button
                  kind="plain"
                  danger
                  title="Remove"
                  busy={busy === token.id}
                  disabled={Boolean(busy)}
                  onPress={() =>
                    run(token.id, async () => {
                      await removeToken(token.id);
                      if (made?.id === token.id) setMade(null);
                    })
                  }
                />
              </View>
            ))}
          </View>
        )}
        <Button
          icon="add"
          title="Make a token"
          busy={busy === 'token'}
          disabled={Boolean(busy)}
          onPress={() =>
            run('token', async () => {
              setCopied(false);
              setMade(await makeToken());
            })
          }
        />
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
  code: { fontFamily: code, fontSize: 14, lineHeight: 20 },
  made: { gap: 8, padding: 14 },
  madeEnd: { flexDirection: 'row', alignItems: 'center', gap: 10 },
});
