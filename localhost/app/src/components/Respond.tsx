import { Ionicons } from '@expo/vector-icons';
import { useState } from 'react';
import { Linking, Pressable, StyleSheet, Text, TextInput, View, type StyleProp, type ViewStyle } from 'react-native';

import { isOver } from '../lib/format';
import { canWrite, type Pick, type Response } from '../lib/state';
import { useStore } from '../lib/store';
import { radius, rounded, shadow, type, useTheme, wash } from '../lib/theme';
import { Rule } from './Facts';
import { Tap } from './Tap';

/** "Book direct": the one filled button, which leaves for the host's own site. */
export function Book({ pick, style }: { pick: Pick; style?: StyleProp<ViewStyle> }) {
  const theme = useTheme();
  return (
    <Tap accessibilityRole="link" onPress={() => Linking.openURL(pick.booking_url)} style={[styles.book, rounded(radius.control), shadow.button, { backgroundColor: theme.tint }, style]}>
      <Text style={[type.headline, { color: theme.onTint }]}>Book direct</Text>
      <Ionicons name="arrow-up" size={15} color={theme.onTint} style={styles.out} />
    </Tap>
  );
}

/** "More like this", as a heart on the photo. Filled when it is the response; `plain` is the heart alone, on a white disc.
 * A booked house is saved by its booking, so it shows "Booked" there instead, as on Saved, with nothing to tap that would undo it.
 * A copy that reads only shows a heart that was given, and nothing to tap. */
export function Heart({ slug, plain = false }: { slug: string; plain?: boolean }) {
  const theme = useTheme();
  const { state, respond } = useStore();
  const response = state.client?.responses?.[slug]?.response;
  if (response === 'booked') {
    return (
      <View accessible accessibilityLabel="Booked" style={[styles.booked, plain ? [styles.bookedPlain, shadow.float] : shadow.pill]}>
        <Ionicons name="checkmark-circle" size={plain ? 17 : 14} color={theme.green} />
        <Text style={[plain ? type.subhead : type.caption, styles.bookedText]}>Booked</Text>
      </View>
    );
  }
  const on = response === 'more_like_this';
  if (!canWrite && !on) return null;
  const heart = plain ? (
    <View style={[styles.disc, shadow.float]}>
      <Ionicons name={on ? 'heart' : 'heart-outline'} size={19} color={on ? theme.tint : '#221F1A'} />
    </View>
  ) : (
    <View style={styles.heart}>
      <Ionicons name="heart" size={27} color={on ? theme.tint : 'rgba(20,16,10,0.42)'} style={styles.layer} />
      <Ionicons name="heart-outline" size={27} color="#FFFFFF" />
    </View>
  );
  if (!canWrite) {
    return (
      <View accessible accessibilityLabel="More like this">
        {heart}
      </View>
    );
  }
  return (
    <Tap accessibilityRole="button" accessibilityLabel="More like this" accessibilityState={{ selected: on }} to={0.86} hitSlop={10} onPress={() => respond(slug, 'more_like_this')}>
      {heart}
    </Tap>
  );
}

/** `action` is what the button says before it is chosen, `label` after: "Mark booked" becomes "Booked". */
const CHOICES: { value: Response; label: string; action: string; icon: keyof typeof Ionicons.glyphMap }[] = [
  { value: 'booked', label: 'Booked', action: 'Mark booked', icon: 'checkmark-circle' },
  { value: 'not_for_me', label: 'Not for me', action: 'Not for me', icon: 'close-circle' },
];

/** "Mark booked" and "Not for me", side by side, and, after a stay that was booked, the one-line verdict. A copy that reads
 * only shows the verdict alone, when there is one. `rule` is a line above it all, drawn only when there is something. */
export function Respond({ slug, pick, rule = false }: { slug: string; pick: Pick; rule?: boolean }) {
  const theme = useTheme();
  const { state, respond, review } = useStore();
  const response = state.client?.responses?.[slug]?.response;
  const verdict = state.client?.verdicts?.[slug]?.text;
  const [draft, setDraft] = useState('');
  const stayed = response === 'booked' && isOver(pick.weekend, pick.nights);
  const colour = { booked: theme.green, not_for_me: theme.label, more_like_this: theme.tint };
  const said = verdict ? (
    <View style={[styles.verdict, rounded(radius.control), { backgroundColor: theme.fill }]}>
      <Text style={[type.footnote, { color: theme.secondary }]}>{canWrite ? 'Your verdict' : 'Verdict'}</Text>
      <Text style={[type.body, { color: theme.label }]}>{verdict}</Text>
    </View>
  ) : null;
  if (!canWrite && !(stayed && said)) return null;

  return (
    <>
      {rule && <Rule />}
      <View style={styles.all}>
        {canWrite && (
          <View style={styles.choices}>
            {CHOICES.map(({ value, label, action, icon }) => {
              const on = response === value;
              return (
                <View key={value} style={styles.choice}>
                  <Tap
                    accessibilityRole="button"
                    accessibilityState={{ selected: on }}
                    onPress={() => respond(slug, value)}
                    style={[styles.quiet, rounded(radius.control), { borderColor: on ? colour[value] : theme.separator, backgroundColor: on ? wash(colour[value], 0.08) : theme.card }]}>
                    {on && <Ionicons name={icon} size={17} color={colour[value]} />}
                    <Text style={[type.subhead, styles.quietText, { color: on ? colour[value] : theme.label }]} numberOfLines={1}>
                      {on ? label : action}
                    </Text>
                  </Tap>
                </View>
              );
            })}
          </View>
        )}
        {stayed &&
          (said ?? (
            <View style={styles.review}>
              <Text style={[type.headline, { color: theme.label }]}>How was it?</Text>
              <View style={[styles.field, rounded(radius.control), { backgroundColor: theme.fill }]}>
                <TextInput
                  value={draft}
                  onChangeText={setDraft}
                  onSubmitEditing={() => review(slug, draft)}
                  placeholder="One line"
                  placeholderTextColor={theme.tertiary}
                  maxLength={200}
                  returnKeyType="send"
                  accessibilityLabel={`Your verdict on ${pick.name}`}
                  style={[type.body, styles.input, { color: theme.label }]}
                />
                <Pressable accessibilityRole="button" accessibilityLabel="Save your verdict" disabled={!draft.trim()} onPress={() => review(slug, draft)} hitSlop={8}>
                  <Ionicons name="arrow-up-circle" size={30} color={draft.trim() ? theme.tint : theme.tertiary} />
                </Pressable>
              </View>
            </View>
          ))}
      </View>
    </>
  );
}

const styles = StyleSheet.create({
  all: { gap: 10 },
  book: { height: 48, paddingHorizontal: 22, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6 },
  out: { transform: [{ rotate: '45deg' }] },
  disc: { width: 36, height: 36, borderRadius: 18, alignItems: 'center', justifyContent: 'center', backgroundColor: 'rgba(255,255,255,0.96)' },
  heart: { width: 30, height: 30, alignItems: 'center', justifyContent: 'center' },
  layer: { position: 'absolute' },
  booked: { flexDirection: 'row', alignItems: 'center', gap: 5, height: 28, paddingHorizontal: 10, borderRadius: 14, margin: 2, backgroundColor: 'rgba(255,255,255,0.96)' },  // the drive plate's size, beside it
  bookedPlain: { height: 36, paddingLeft: 10, paddingRight: 12, borderRadius: 18, margin: 0 },  // the Back disc's height
  bookedText: { color: '#221F1A' },
  choices: { flexDirection: 'row', gap: 10 },
  choice: { flex: 1 },
  quiet: { height: 44, borderWidth: 1, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 6, paddingHorizontal: 8 },
  quietText: { fontWeight: '600' },
  review: { gap: 8, marginTop: 6 },
  field: { flexDirection: 'row', alignItems: 'center', gap: 8, paddingLeft: 14, paddingRight: 8, height: 46 },
  input: { flex: 1, minWidth: 0, lineHeight: undefined, paddingVertical: 0 },
  verdict: { gap: 2, padding: 14, marginTop: 6 },
});
