// "Add a place": a person sends the address of a house they know, which the next crawl of their region reads. The
// server answers at once; nothing is written to the state, so the picks and their quotes stay the extractor's.
import { Ionicons } from '@expo/vector-icons';
import { useState } from 'react';
import { StyleSheet, Text, TextInput, View } from 'react-native';

import { Refused } from '../lib/api';
import { addPlace } from '../lib/places';
import { radius, rounded, type, useTheme } from '../lib/theme';
import { Button } from './Button';
import { Said } from './Form';

export function AddPlace() {
  const theme = useTheme();
  const [open, setOpen] = useState(false);
  const [url, setUrl] = useState('');
  const [saved, setSaved] = useState('');
  const [problem, setProblem] = useState('');
  const [busy, setBusy] = useState(false);

  const close = () => {
    setOpen(false);
    setUrl('');
    setSaved('');
    setProblem('');
  };

  const send = async () => {
    if (!url.trim() || busy) return;
    setBusy(true);
    setProblem('');
    setSaved('');
    try {
      const kept = await addPlace(url.trim());
      setUrl('');
      setSaved(kept.status === 'known' ? 'That house is already in the queue.' : 'Added. It goes in with the next crawl.');
    } catch (e) {
      setProblem(e instanceof Refused ? e.message : 'Could not reach Upstate.');
    } finally {
      setBusy(false);
    }
  };

  if (!open) {
    return <Button icon="add" title="Add a place" onPress={() => setOpen(true)} />;
  }
  return (
    <View style={[styles.form, rounded(radius.card), { backgroundColor: theme.card, borderColor: theme.edge }]}>
      <View style={styles.head}>
        <Text style={[type.headline, { color: theme.label }]}>A house's own website</Text>
        <Button kind="plain" icon="close" title="Close" onPress={close} />
      </View>
      <Text style={[type.subhead, { color: theme.secondary }]}>Not Airbnb, Vrbo or a directory: we read the host's own page.</Text>
      <View style={[styles.field, rounded(radius.control), { backgroundColor: theme.fill }]}>
        <Ionicons name="link" size={17} color={theme.tertiary} />
        <TextInput
          value={url}
          onChangeText={setUrl}
          onSubmitEditing={send}
          placeholder="https://"
          placeholderTextColor={theme.tertiary}
          autoCapitalize="none"
          autoCorrect={false}
          keyboardType="url"
          inputMode="url"
          returnKeyType="send"
          accessibilityLabel="The address of the house's website"
          style={[type.body, styles.input, { color: theme.label }]}
        />
      </View>
      <Button kind="filled" title="Add it" busy={busy} disabled={!url.trim()} onPress={send} />
      <Said problem={problem} />
      {saved ? <Text style={[type.subhead, { color: theme.green }]}>{saved}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  form: { gap: 12, padding: 16, borderWidth: StyleSheet.hairlineWidth },
  head: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  field: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingHorizontal: 14, height: 46 },
  input: { flex: 1, minWidth: 0, lineHeight: undefined, paddingVertical: 0 },
});
