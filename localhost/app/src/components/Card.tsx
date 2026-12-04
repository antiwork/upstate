import { Ionicons } from '@expo/vector-icons';
import { Link } from 'expo-router';
import { StyleSheet, Text, View } from 'react-native';

import { drive, weekendSpan } from '../lib/format';
import type { Pick } from '../lib/state';
import { radius, rounded, shadow, type, useTheme } from '../lib/theme';
import { Price } from './Facts';
import { Photos } from './Photos';
import { Book, Heart, Respond } from './Respond';
import { Tap } from './Tap';

/**
 * One pick: a white card lifted off the page, the photo set into it with its own corners, the drive on a plate over
 * the photo and the heart beside it, then the name, which opens the house, why this one, the price, and "Book direct".
 */
export function Card({ slug, pick, arrows = false }: { slug: string; pick: Pick; arrows?: boolean }) {
  const theme = useTheme();
  return (
    <View style={[styles.card, rounded(radius.card), shadow.card, { backgroundColor: theme.card, borderColor: theme.edge }]}>
      <View style={[styles.photo, rounded(radius.photo)]}>
        <Photos photos={pick.photos} name={pick.name} aspect={10 / 9} arrows={arrows} />
        <View style={[styles.plate, shadow.pill]}>
          <Ionicons name="car-outline" size={14} color="#221F1A" />
          <Text style={[type.caption, styles.plateText]}>{drive(pick.drive_minutes)}</Text>
        </View>
        <View style={styles.heart}>
          <Heart slug={slug} />
        </View>
      </View>
      <View style={styles.text}>
        <Link href={{ pathname: '/property/[slug]', params: { slug } }} asChild>
          <Tap accessibilityRole="link" to={0.985} style={styles.head}>
            <View style={styles.names}>
              <Text style={[type.headline, styles.name, { color: theme.label }]}>{pick.name}</Text>
              <Text style={[type.subhead, { color: theme.secondary }]}>
                {pick.town} · Sleeps {pick.sleeps}
              </Text>
            </View>
          </Tap>
        </Link>
        <Text style={[type.subhead, styles.why, { color: theme.label }]}>{pick.why}</Text>
        <Price from={pick.price_from} total={pick.dates === 'open' ? pick.nights_total : null} nights={pick.nights} />
        {pick.dates === 'open' ? <Text style={[type.footnote, { color: theme.secondary }]}>Open {weekendSpan(pick.weekend, pick.nights)} when last checked</Text> : null}
        <Book pick={pick} />
        <Respond slug={slug} pick={pick} />
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { padding: 10, borderWidth: StyleSheet.hairlineWidth },
  photo: { overflow: 'hidden' },
  plate: { position: 'absolute', top: 12, left: 12, flexDirection: 'row', alignItems: 'center', gap: 5, paddingHorizontal: 10, height: 28, borderRadius: 14, backgroundColor: 'rgba(255,255,255,0.96)' },
  plateText: { color: '#221F1A' },
  heart: { position: 'absolute', top: 10, right: 10 },
  text: { paddingHorizontal: 8, paddingTop: 14, paddingBottom: 8, gap: 12 },
  head: { flexDirection: 'row', alignItems: 'center', gap: 8 },
  names: { flex: 1, minWidth: 0, gap: 2 },
  name: { fontSize: 18, lineHeight: 23 },
  why: { lineHeight: 22 },
});
