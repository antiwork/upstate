import { Ionicons } from '@expo/vector-icons';
import { Link } from 'expo-router';
import { Image, StyleSheet, Text, View } from 'react-native';

import { Empty, Page, Title } from '../../components/Page';
import { Tap } from '../../components/Tap';
import { weekendSpan } from '../../lib/format';
import { useStore } from '../../lib/store';
import { radius, shadow, type, useTheme, useWide } from '../../lib/theme';

export default function Saved() {
  const theme = useTheme();
  const wide = useWide();
  const { state, saved } = useStore();
  if (!saved.length) {
    return (
      <Page tab>
        <Title title="Saved" />
        <Empty icon="heart-outline" title="Nothing saved" />
      </Page>
    );
  }
  return (
    <Page tab>
      <Title title="Saved" />
      <View style={styles.grid}>
        {saved.map(([slug, pick]) => {
          const booked = state.client?.responses?.[slug]?.response === 'booked';
          return (
            <View key={slug} style={wide ? styles.cellWide : styles.cell}>
              <Link href={{ pathname: '/property/[slug]', params: { slug } }} asChild>
                <Tap accessibilityRole="link" style={styles.tile}>
                  <View>
                    {pick.photos[0] ? (
                      <Image source={{ uri: pick.photos[0] }} style={[styles.photo, { backgroundColor: theme.fill }]} accessibilityLabel="" />
                    ) : (
                      <View style={[styles.photo, { backgroundColor: theme.fill }]} />
                    )}
                    <View style={[styles.mark, shadow.pill]}>
                      <Ionicons name={booked ? 'checkmark-circle' : 'heart'} size={14} color={booked ? theme.green : theme.tint} />
                      {booked && <Text style={[type.caption, styles.markText]}>Booked</Text>}
                    </View>
                  </View>
                  <View style={styles.text}>
                    <Text style={[type.headline, { color: theme.label }]} numberOfLines={1}>
                      {pick.name}
                    </Text>
                    <Text style={[type.subhead, { color: theme.secondary }]} numberOfLines={1}>
                      {pick.town}
                    </Text>
                    <Text style={[type.subhead, { color: theme.secondary }]} numberOfLines={1}>
                      {weekendSpan(pick.weekend, pick.nights)}
                    </Text>
                  </View>
                </Tap>
              </Link>
            </View>
          );
        })}
      </View>
    </Page>
  );
}

const styles = StyleSheet.create({
  grid: { flexDirection: 'row', flexWrap: 'wrap', marginHorizontal: -8, rowGap: 24 },
  cell: { width: '50%', paddingHorizontal: 8 },
  cellWide: { width: '25%', paddingHorizontal: 8 },
  tile: { gap: 10 },
  photo: { width: '100%', aspectRatio: 1, borderRadius: radius.photo },
  mark: { position: 'absolute', top: 10, left: 10, flexDirection: 'row', alignItems: 'center', gap: 4, height: 26, minWidth: 26, paddingHorizontal: 6, borderRadius: 13, justifyContent: 'center', backgroundColor: 'rgba(255,255,255,0.96)' },
  markText: { color: '#221F1A', paddingRight: 2 },
  text: { gap: 1 },
});
