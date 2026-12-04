import { Ionicons } from '@expo/vector-icons';
import { router, useLocalSearchParams } from 'expo-router';
import { useState } from 'react';
import { Linking, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { Fact, Price, Rule } from '../../components/Facts';
import { Empty } from '../../components/Page';
import { Photos } from '../../components/Photos';
import { Book, Heart, Respond } from '../../components/Respond';
import { Tap } from '../../components/Tap';
import { contact, drive, nights, weekendSpan } from '../../lib/format';
import { useStore } from '../../lib/store';
import { radius, rounded, shadow, type, useTheme, useWide } from '../../lib/theme';

const back = () => (router.canGoBack() ? router.back() : router.replace('/'));

/** The way back, on a white disc that floats over the photo. */
function Back() {
  return (
    <Tap accessibilityRole="button" accessibilityLabel="Back" to={0.86} hitSlop={10} onPress={back} style={[styles.disc, shadow.float]}>
      <Ionicons name="chevron-back" size={19} color="#221F1A" />
    </Tap>
  );
}

/** What the host says of the house: three lines, and the rest on a tap. */
function About({ text }: { text: string }) {
  const theme = useTheme();
  const [open, setOpen] = useState(false);
  const long = text.length > 150;
  return (
    <View style={styles.block}>
      <Text style={[type.body, { color: theme.label }]} numberOfLines={open || !long ? undefined : 3}>
        {text}
      </Text>
      {long && (
        <Pressable accessibilityRole="button" onPress={() => setOpen(!open)} hitSlop={8}>
          <Text style={[type.headline, styles.more, { color: theme.label }]}>{open ? 'Show less' : 'Show more'}</Text>
        </Pressable>
      )}
    </View>
  );
}

export default function Property() {
  const theme = useTheme();
  const wide = useWide();
  const insets = useSafeAreaInsets();
  const { slug } = useLocalSearchParams<{ slug: string }>();
  const { state } = useStore();
  const pick = state.display?.picks?.[slug];
  if (!pick) {
    return (
      <View style={[styles.screen, { backgroundColor: theme.card, paddingTop: insets.top + 8 }]}>
        <View style={styles.alone}>
          <Back />
        </View>
        <Empty icon="home-outline" title="Not found" />
      </View>
    );
  }
  const host = pick.booking_url.replace(/^https?:\/\/(www\.)?/, '').split('/')[0];
  const who = contact(pick.manager);
  return (
    <View style={[styles.screen, { backgroundColor: theme.card }]}>
      <ScrollView contentContainerStyle={[styles.column, wide && styles.columnWide, { paddingBottom: 96 + insets.bottom }]}>
        <View style={wide ? [styles.photosWide, rounded(radius.card)] : undefined}>
          <Photos photos={pick.photos} name={pick.name} aspect={wide ? 16 / 9 : 1} arrows={wide} count />
          <View style={[styles.over, { top: (wide ? 0 : insets.top) + 12 }]} pointerEvents="box-none">
            <Back />
            <Heart slug={slug} plain />
          </View>
        </View>
        <View style={[styles.body, wide && styles.bodyWide]}>
          <View style={styles.head}>
            <Text accessibilityRole="header" style={[type.title1, { color: theme.label }]}>
              {pick.name}
            </Text>
            <Text style={[type.body, { color: theme.secondary }]}>
              {pick.town} · Sleeps {pick.sleeps}
            </Text>
          </View>
          <Rule />
          <View style={styles.host}>
            <View style={[styles.face, { backgroundColor: theme.fill }]}>
              <Ionicons name="person" size={20} color={theme.tint} />
            </View>
            <View style={styles.words}>
              <Text style={[type.subhead, { color: theme.secondary }]}>Run by</Text>
              {!!who.name && <Text style={[type.headline, { color: theme.label }]}>{who.name}</Text>}
              {!!who.tel && (
                <Text accessibilityRole="link" onPress={() => Linking.openURL(who.tel!)} numberOfLines={1} style={[type.subhead, { color: theme.tint }]}>
                  {who.phone}
                </Text>
              )}
            </View>
          </View>
          <Rule />
          <View style={styles.facts}>
            <Fact icon="car-outline" value={drive(pick.drive_minutes)} label="Drive" />
            <Fact icon="calendar-outline" value={weekendSpan(pick.weekend, pick.nights)} label={`${nights(pick.nights)} · ${pick.dates === 'open' ? 'open when last checked' : 'check dates on site'}`} />
            <Fact icon="globe-outline" value={host} label={pick.also_on_airbnb ? 'Booking · also on Airbnb' : 'Booking'} />
          </View>
          <Rule />
          <View style={styles.block}>
            <Text accessibilityRole="header" style={[type.title3, { color: theme.label }]}>
              Why this one
            </Text>
            <Text style={[type.body, { color: theme.label }]}>{pick.why}</Text>
          </View>
          <Rule />
          <View style={styles.block}>
            <Text accessibilityRole="header" style={[type.title3, { color: theme.label }]}>
              About
            </Text>
            <About text={pick.description} />
          </View>
          <Rule />
          <Respond slug={slug} pick={pick} />
        </View>
      </ScrollView>
      <View style={[styles.bar, shadow.bar, { backgroundColor: theme.card, paddingBottom: insets.bottom + 12 }]}>
        <View style={[styles.barRow, wide && styles.barWide]}>
          <Price from={pick.price_from} total={pick.dates === 'open' ? pick.nights_total : null} nights={pick.nights} stacked />
          <Book pick={pick} />
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  alone: { paddingHorizontal: 16, alignItems: 'flex-start' },
  column: { width: '100%' },
  columnWide: { maxWidth: 760, alignSelf: 'center', paddingTop: 24, paddingHorizontal: 24 },
  photosWide: { overflow: 'hidden' },
  over: { position: 'absolute', left: 16, right: 16, flexDirection: 'row', justifyContent: 'space-between' },
  disc: { width: 36, height: 36, borderRadius: 18, alignItems: 'center', justifyContent: 'center', backgroundColor: 'rgba(255,255,255,0.96)' },
  body: { paddingHorizontal: 24, paddingTop: 22, gap: 22 },
  bodyWide: { paddingHorizontal: 0 },
  head: { gap: 4 },
  host: { flexDirection: 'row', alignItems: 'center', gap: 14 },
  face: { width: 44, height: 44, borderRadius: 22, alignItems: 'center', justifyContent: 'center' },
  words: { flex: 1, minWidth: 0, gap: 1 },
  facts: { gap: 20 },
  block: { gap: 10 },
  more: { textDecorationLine: 'underline' },
  bar: { position: 'absolute', left: 0, right: 0, bottom: 0, paddingTop: 12, paddingHorizontal: 24 },
  barRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 16 },
  barWide: { width: '100%', maxWidth: 712, alignSelf: 'center' },
});
