// The picks on a map: plain map tiles laid under pins, so a phone and a browser show the same picture and the app
// needs no map library, no key and no change to its native build. Tiles are the public topographic ones of the US
// government's national map. A pin opens its house; the home base is the one grey dot.
import { Ionicons } from '@expo/vector-icons';
import { useRouter } from 'expo-router';
import { useState } from 'react';
import { Image, StyleSheet, Text, View } from 'react-native';

import type { Pick } from '../lib/state';
import { radius, rounded, shadow, type, useTheme } from '../lib/theme';
import { Tap } from './Tap';

const TILE = 256; // the pixels of one tile, as every map service draws them
const MOST = 13; // the closest the map goes: a house and its town, and no further
const ROOM = 64; // the space a pin and its name need inside the edge of the map
const tile = (z: number, x: number, y: number) =>
  `https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/${z}/${y}/${x}`;

/** Where a place is on the map at one zoom, in pixels of the whole world: the projection every tile service uses. */
function world(lat: number, lng: number, z: number) {
  const scale = TILE * 2 ** z;
  const sin = Math.min(Math.max(Math.sin((lat * Math.PI) / 180), -0.9999), 0.9999);
  return { x: ((lng + 180) / 360) * scale, y: (0.5 - Math.log((1 + sin) / (1 - sin)) / (4 * Math.PI)) * scale };
}

type Spot = { slug: string; pick: Pick; lat: number; lng: number };

/** The closest zoom at which every place is on the map, and the middle of them. */
function frame(points: { lat: number; lng: number }[], width: number, height: number) {
  const fits = (z: number) => {
    const at = points.map((p) => world(p.lat, p.lng, z));
    const xs = at.map((p) => p.x);
    const ys = at.map((p) => p.y);
    return { ok: Math.max(...xs) - Math.min(...xs) <= width - 2 * ROOM && Math.max(...ys) - Math.min(...ys) <= height - 2 * ROOM, at };
  };
  let z = MOST;
  let found = fits(z);
  while (!found.ok && z > 1) found = fits(--z);
  const xs = found.at.map((p) => p.x);
  const ys = found.at.map((p) => p.y);
  return { z, x: (Math.min(...xs) + Math.max(...xs)) / 2, y: (Math.min(...ys) + Math.max(...ys)) / 2 };
}

/**
 * A house on the map: the icon of a house on its point and its name on one side, and a tap that opens the house. It
 * goes through the router rather than <Link asChild>, which hands its child to a slot that writes an array of styles
 * out as numbered properties a browser refuses, and leaves the tap with no size to hit. Every other name sits on the
 * left, so two houses close together keep both their names.
 */
function Pin({ spot, at, leftward, theme }: { spot: Spot; at: { x: number; y: number }; leftward: boolean; theme: ReturnType<typeof useTheme> }) {
  const router = useRouter();
  return (
    <View style={[styles.pin, { left: at.x - 15, top: at.y - 15 }]}>
      <Tap
        accessibilityRole="link"
        accessibilityLabel={spot.pick.name}
        to={0.9}
        hitSlop={6}
        onPress={() => router.push({ pathname: '/property/[slug]', params: { slug: spot.slug } })}
        style={styles.hit}>
        <View style={[styles.dot, shadow.pill, { backgroundColor: theme.tint, borderColor: theme.card }]}>
          <Ionicons name="home" size={13} color={theme.onTint} />
        </View>
        <View style={[styles.label, leftward ? styles.labelLeft : styles.labelRight]}>
          <View style={[styles.name, rounded(8), shadow.pill, { backgroundColor: theme.card }]}>
            <Text style={[type.caption, { color: theme.label }]} numberOfLines={1}>
              {spot.pick.name}
            </Text>
          </View>
        </View>
      </Tap>
    </View>
  );
}

/**
 * The picks and the home base on one map. `height` is set by the screen, since the map has no size of its own.
 */
export function Map({ spots, home, height }: { spots: Spot[]; home?: { lat: number; lng: number }; height: number }) {
  const theme = useTheme();
  const [width, setWidth] = useState(0);
  const points = [...(home ? [home] : []), ...spots];
  if (!width || !points.length) {
    return <View onLayout={(e) => setWidth(e.nativeEvent.layout.width)} style={[styles.map, rounded(radius.card), { height, backgroundColor: theme.fill }]} />;
  }
  const { z, x, y } = frame(points, width, height);
  const left = x - width / 2;
  const top = y - height / 2;
  const count = 2 ** z;
  const tiles: { key: string; x: number; y: number }[] = [];
  for (let tx = Math.floor(left / TILE); tx <= Math.floor((left + width) / TILE); tx += 1) {
    for (let ty = Math.floor(top / TILE); ty <= Math.floor((top + height) / TILE); ty += 1) {
      if (ty < 0 || ty >= count) continue; // above the north pole and under the south one
      tiles.push({ key: `${z}/${ty}/${((tx % count) + count) % count}`, x: tx, y: ty }); // the world goes round: x wraps
    }
  }
  return (
    <View onLayout={(e) => setWidth(e.nativeEvent.layout.width)} style={[styles.map, rounded(radius.card), { height, backgroundColor: theme.fill }]}>
      {tiles.map((t) => (
        <Image
          key={t.key}
          source={{ uri: tile(z, Number(t.key.split('/')[2]), t.y) }}
          style={[styles.tile, { left: t.x * TILE - left, top: t.y * TILE - top }]}
          accessibilityIgnoresInvertColors
        />
      ))}
      {home ? (
        <View style={[styles.home, { left: world(home.lat, home.lng, z).x - left - 7, top: world(home.lat, home.lng, z).y - top - 7, borderColor: theme.card }]} />
      ) : null}
      {spots.map((spot, i) => {
        const at = world(spot.lat, spot.lng, z);
        return <Pin key={spot.slug} spot={spot} at={{ x: at.x - left, y: at.y - top }} leftward={i % 2 === 1} theme={theme} />;
      })}
      <Text style={[type.caption, styles.credit, { color: theme.secondary }]}>USGS</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  map: { overflow: 'hidden', position: 'relative' },
  tile: { position: 'absolute', width: TILE, height: TILE },
  home: { position: 'absolute', width: 14, height: 14, borderRadius: 7, borderWidth: 3, backgroundColor: '#6E665A' },
  pin: { position: 'absolute', zIndex: 2 }, // over the tiles and the home dot: a pin is never under a tile
  hit: { width: 30, height: 30 }, // the house itself is what a finger, or a pointer, lands on
  label: { position: 'absolute', top: 0, width: 140, alignItems: 'center' }, // a name is wider than its house
  labelRight: { left: 34 }, // on the right of the house, and on the left for the next one
  labelLeft: { right: 34 },
  dot: { width: 30, height: 30, borderRadius: 15, borderWidth: 2, alignItems: 'center', justifyContent: 'center' },
  name: { maxWidth: 140, paddingHorizontal: 7, paddingVertical: 3 },
  credit: { position: 'absolute', right: 8, bottom: 6, fontSize: 10, opacity: 0.7 },
});
