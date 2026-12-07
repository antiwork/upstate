import { router } from 'expo-router';
import { useState } from 'react';
import { Image, KeyboardAvoidingView, Platform, ScrollView, StyleSheet, Text, useColorScheme, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { Button } from '../components/Button';
import { Field, form, Mark, Said, useWork } from '../components/Form';
import { call } from '../lib/api';
import { rounded, shadow, type, useTheme, useWide } from '../lib/theme';
import { NAME } from '../lib/name';

/**
 * What someone signed out sees first: what Localhost is, the waitlist, and on the web a real screen of the app, light or
 * dark as the page is. Like the shots in docs/, both are of demo houses. An account takes an invite, which comes as a
 * link to /join.
 */
export default function Welcome() {
  const theme = useTheme();
  const wide = useWide();
  const insets = useSafeAreaInsets();
  const dark = useColorScheme() === 'dark';
  const [email, setEmail] = useState('');
  const [listed, setListed] = useState(false);
  const { busy, problem, run } = useWork<'wait'>();

  const submit = () => {
    const address = email.trim();
    if (!address || busy) return;
    run('wait', async () => {
      await call('POST', '/v1/waitlist', { email: address });
      setListed(true);
    });
  };

  return (
    <KeyboardAvoidingView style={[styles.fill, { backgroundColor: theme.ground }]} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <ScrollView
        keyboardShouldPersistTaps="handled"
        contentContainerStyle={[styles.page, wide && styles.across, { paddingTop: insets.top + 48, paddingBottom: insets.bottom + 48 }]}>
        <View style={[styles.words, wide && styles.wordsAcross]}>
          <Mark />
          <View style={form.head}>
            <Text accessibilityRole="header" style={[type.largeTitle, { color: theme.label }]}>
              {NAME}
            </Text>
            <Text style={[type.body, { color: theme.secondary }]}>
              Up to three well-run houses a month that are not on Airbnb, for a weekend within driving distance of home.
            </Text>
          </View>
          {listed ? (
            <Text accessibilityLiveRegion="polite" style={[type.headline, styles.listed, { color: theme.label }]}>
              You’re on the list.
            </Text>
          ) : (
            <View style={form.fields}>
              <Field kind="email" textContentType="emailAddress" value={email} onChangeText={setEmail} returnKeyType="go" onSubmitEditing={submit} />
              <Button kind="filled" title="Join the waitlist" busy={busy === 'wait'} disabled={!email.trim()} onPress={submit} />
            </View>
          )}
          <Said problem={problem} />
          <Button kind="plain" title="Have an account? Sign in" style={styles.start} onPress={() => router.push('/sign-in')} />
        </View>
        {Platform.OS === 'web' && (
          <View style={[styles.shot, wide && styles.shotAcross, rounded(28), shadow.card, { borderColor: theme.edge }]}>
            <Image
              source={dark ? require('../../assets/picks-dark.png') : require('../../assets/picks.png')}
              accessibilityLabel={`The Picks screen of ${NAME}`}
              style={styles.image}
            />
          </View>
        )}
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  fill: { flex: 1 },
  page: { flexGrow: 1, width: '100%', maxWidth: 400, alignSelf: 'center', paddingHorizontal: 24, gap: 56 },
  across: { maxWidth: 1000, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 96 },
  words: { gap: 16 },
  wordsAcross: { width: 400 },
  listed: { minHeight: 48, paddingTop: 12 },
  // The words line up with the text above; the 4 points of padding on each side are for the finger.
  start: { alignSelf: 'flex-start', marginHorizontal: -4 },
  shot: { width: '100%', aspectRatio: 780 / 1328, borderWidth: 1, overflow: 'hidden' },
  shotAcross: { width: 340 },
  image: { width: '100%', height: '100%' },
});
