import { Ionicons } from '@expo/vector-icons';
import { useState } from 'react';
import { StyleSheet, Text, View } from 'react-native';

import { AddPlace } from '../../components/AddPlace';
import { Card } from '../../components/Card';
import { Map } from '../../components/Map';
import { Empty, Page, Title } from '../../components/Page';
import { Tap } from '../../components/Tap';
import { nights as stay, weekendSpan } from '../../lib/format';
import { useStore } from '../../lib/store';
import { radius, rounded, type, useTheme, useWide } from '../../lib/theme';

/** The picks as cards, or the same picks on a map: one button swaps them. */
function Switch({ map, onPress }: { map: boolean; onPress: () => void }) {
  const theme = useTheme();
  return (
    <Tap
      accessibilityRole="button"
      accessibilityLabel={map ? 'Show the picks as cards' : 'Show the picks on a map'}
      onPress={onPress}
      style={[styles.switch, rounded(radius.control), { backgroundColor: theme.card, borderColor: theme.separator }]}>
      <Ionicons name={map ? 'grid-outline' : 'map-outline'} size={17} color={theme.label} />
      <Text style={[type.subhead, styles.switchText, { color: theme.label }]}>{map ? 'Picks' : 'Map'}</Text>
    </Tap>
  );
}

export default function Picks() {
  const wide = useWide();
  const theme = useTheme();
  const { state, picks } = useStore();
  const [map, setMap] = useState(false);
  const { weekend, nights } = state.display ?? {};
  const spots = picks.flatMap(([slug, pick]) =>
    typeof pick.lat === 'number' && typeof pick.lng === 'number' ? [{ slug, pick, lat: pick.lat, lng: pick.lng }] : [],
  );
  const home = state.display?.home;
  const note = weekend ? `${weekendSpan(weekend, nights ?? 2)} · ${stay(nights ?? 2)}` : undefined;
  const toggle = spots.length ? <Switch map={map} onPress={() => setMap(!map)} /> : null;

  return (
    <Page tab>
      <Title title="Picks" note={note} />
      {map && spots.length ? (
        <Map spots={spots} home={home} height={wide ? 560 : 420} />
      ) : picks.length ? (
        <View style={wide ? styles.grid : styles.list}>
          {picks.map(([slug, pick]) => (
            <View key={slug} style={wide ? styles.cell : undefined}>
              <Card slug={slug} pick={pick} arrows={wide} />
            </View>
          ))}
        </View>
      ) : (
        <Empty icon="home-outline" title="No picks yet" />
      )}
      <View style={[styles.foot, wide && styles.footWide]}>
        {toggle}
        <AddPlace />
      </View>
      {map && spots.length && !home ? (
        <Text style={[type.footnote, { color: theme.secondary }]}>The map has no place to start you from yet.</Text>
      ) : null}
    </Page>
  );
}

const styles = StyleSheet.create({
  list: { gap: 20 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 24, alignItems: 'flex-start' },
  cell: { flexGrow: 1, flexBasis: 300, maxWidth: 420 },
  foot: { gap: 12 },
  footWide: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  switch: { height: 44, paddingHorizontal: 16, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: 7, borderWidth: 1, alignSelf: 'flex-start' },
  switchText: { fontWeight: '600' },
});
