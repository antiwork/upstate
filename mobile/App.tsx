import { StatusBar } from 'expo-status-bar';
import { useCallback, useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Image,
  Linking,
  Pressable,
  RefreshControl,
  SafeAreaView,
  ScrollView,
  StyleSheet,
  Text,
  View,
} from 'react-native';

const API_BASE = process.env.EXPO_PUBLIC_API_BASE ?? 'http://127.0.0.1:8089';
const USER_ID = process.env.EXPO_PUBLIC_USER_ID ?? '1';

type Pick = {
  rank: number;
  id: number;
  name: string;
  town: string;
  kind: string;
  price_min: number | null;
  price_max: number | null;
  amenities: string[];
  why: string;
  watch: string;
  booking_url: string | null;
  url: string;
  photos: { url: string; alt: string; floor_plan: boolean }[];
  floor_plan: string | null;
};

type Picks = {
  user: number;
  month: string;
  note: string;
  model: string;
  picks: Pick[];
};

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

function monthLabel(month: string) {
  const [y, m] = month.split('-').map(Number);
  return `${MONTHS[(m || 1) - 1]} ${y}`;
}

function price(p: Pick) {
  if (p.price_min && p.price_max && p.price_min !== p.price_max) return `$${p.price_min}–${p.price_max} a night`;
  if (p.price_min) return `$${p.price_min} a night`;
  return 'Rate on their site';
}

export default function App() {
  const [data, setData] = useState<Picks | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [open, setOpen] = useState<number | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/api/picks?user=${USER_ID}`);
      if (!res.ok) throw new Error(`The server said ${res.status}`);
      setData(await res.json());
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Could not reach Upstate');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (loading) {
    return (
      <SafeAreaView style={[styles.screen, styles.center]}>
        <StatusBar style="dark" />
        <ActivityIndicator color="#8a4b2a" />
      </SafeAreaView>
    );
  }

  if (error || !data) {
    return (
      <SafeAreaView style={[styles.screen, styles.center]}>
        <StatusBar style="dark" />
        <Text style={styles.kicker}>Upstate</Text>
        <Text style={styles.emptyTitle}>No picks yet</Text>
        <Text style={styles.emptyBody}>{error ?? 'Nothing has been chosen for this month.'}</Text>
        <Pressable style={styles.button} onPress={load}>
          <Text style={styles.buttonText}>Try again</Text>
        </Pressable>
      </SafeAreaView>
    );
  }

  const detail = data.picks.find((p) => p.id === open);

  if (detail) {
    return (
      <SafeAreaView style={styles.screen}>
        <StatusBar style="dark" />
        <ScrollView contentContainerStyle={styles.detailBody}>
          <Pressable onPress={() => setOpen(null)} hitSlop={12}>
            <Text style={styles.back}>← {monthLabel(data.month)}</Text>
          </Pressable>
          <Text style={styles.kicker}>
            {detail.rank} of {data.picks.length} · {detail.kind} in {detail.town}
          </Text>
          <Text style={styles.detailTitle}>{detail.name}</Text>
          <Text style={styles.price}>{price(detail)}</Text>
          {detail.photos.length > 0 && (
            <ScrollView horizontal showsHorizontalScrollIndicator={false} style={styles.gallery}>
              {detail.photos.map((photo) => (
                <View key={photo.url} style={styles.shotWrap}>
                  <Image source={{ uri: photo.url }} style={styles.shot} accessibilityLabel={photo.alt || detail.name} />
                  {photo.floor_plan && <Text style={styles.planTag}>Floor plan</Text>}
                </View>
              ))}
            </ScrollView>
          )}
          <Text style={styles.why}>{detail.why}</Text>
          {detail.amenities.length > 0 && <Text style={styles.amenities}>{detail.amenities.join(' · ')}</Text>}
          <View style={styles.watchBox}>
            <Text style={styles.watchLabel}>Check before booking</Text>
            <Text style={styles.watch}>{detail.watch}</Text>
          </View>
          <Pressable style={styles.button} onPress={() => Linking.openURL(detail.booking_url ?? detail.url)}>
            <Text style={styles.buttonText}>Book direct</Text>
          </Pressable>
          <Text style={styles.footnote}>Upstate links to the property itself, never a middleman.</Text>
        </ScrollView>
      </SafeAreaView>
    );
  }

  return (
    <SafeAreaView style={styles.screen}>
      <StatusBar style="dark" />
      <ScrollView
        contentContainerStyle={styles.body}
        refreshControl={<RefreshControl refreshing={false} onRefresh={load} tintColor="#8a4b2a" />}
      >
        <Text style={styles.kicker}>Upstate · {monthLabel(data.month)}</Text>
        <Text style={styles.title}>Five places worth the drive</Text>
        <Text style={styles.note}>{data.note}</Text>
        {data.picks.map((p) => (
          <Pressable key={p.id} style={styles.card} onPress={() => setOpen(p.id)}>
            {p.photos.length > 0 && (
              <Image source={{ uri: p.photos[0].url }} style={styles.cardPhoto} accessibilityLabel={p.photos[0].alt || p.name} />
            )}
            <View style={styles.cardHead}>
              <Text style={styles.rank}>{p.rank}</Text>
              <View style={{ flex: 1 }}>
                <Text style={styles.name}>{p.name}</Text>
                <Text style={styles.sub}>
                  {p.town} · {price(p)}
                </Text>
              </View>
            </View>
            <Text style={styles.why} numberOfLines={3}>
              {p.why}
            </Text>
          </Pressable>
        ))}
        <Text style={styles.footnote}>
          Chosen by {data.model} from {data.picks.length} shortlisted stays.
        </Text>
      </ScrollView>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1, backgroundColor: '#faf6ef' },
  center: { alignItems: 'center', justifyContent: 'center', padding: 32 },
  body: { padding: 20, paddingBottom: 48 },
  detailBody: { padding: 20, paddingBottom: 56 },
  kicker: { fontSize: 13, letterSpacing: 1.5, textTransform: 'uppercase', color: '#8a4b2a', marginBottom: 8 },
  title: { fontSize: 34, lineHeight: 38, color: '#241c15', fontWeight: '600', marginBottom: 10 },
  note: { fontSize: 15, lineHeight: 22, color: '#5b5147', marginBottom: 24 },
  card: {
    backgroundColor: '#fffdf8',
    borderColor: '#e7ddcf',
    borderWidth: 1,
    borderRadius: 14,
    padding: 16,
    marginBottom: 12,
  },
  cardHead: { flexDirection: 'row', gap: 12, marginBottom: 8 },
  cardPhoto: { width: '100%', height: 176, borderRadius: 10, marginBottom: 12, backgroundColor: '#efe7da' },
  gallery: { marginBottom: 18 },
  shotWrap: { marginRight: 8 },
  shot: { width: 232, height: 156, borderRadius: 10, backgroundColor: '#efe7da' },
  planTag: { fontSize: 11, letterSpacing: 1, textTransform: 'uppercase', color: '#8a4b2a', marginTop: 4 },
  rank: { fontSize: 15, color: '#8a4b2a', fontWeight: '700', width: 18 },
  name: { fontSize: 19, fontWeight: '600', color: '#241c15' },
  sub: { fontSize: 13, color: '#7a6d60', marginTop: 2 },
  why: { fontSize: 15, lineHeight: 21, color: '#3d352c' },
  detailTitle: { fontSize: 32, lineHeight: 36, fontWeight: '600', color: '#241c15', marginTop: 6 },
  back: { fontSize: 15, color: '#8a4b2a', marginBottom: 18 },
  price: { fontSize: 15, color: '#7a6d60', marginBottom: 16 },
  amenities: { fontSize: 13, color: '#7a6d60', marginTop: 14 },
  watchBox: { backgroundColor: '#f3ece0', borderRadius: 12, padding: 14, marginTop: 22, marginBottom: 22 },
  watchLabel: { fontSize: 12, letterSpacing: 1, textTransform: 'uppercase', color: '#8a4b2a', marginBottom: 6 },
  watch: { fontSize: 14, lineHeight: 20, color: '#3d352c' },
  button: { backgroundColor: '#241c15', borderRadius: 12, paddingVertical: 14, alignItems: 'center', marginTop: 8 },
  buttonText: { color: '#faf6ef', fontSize: 16, fontWeight: '600' },
  footnote: { fontSize: 12, color: '#9c8f80', marginTop: 20, textAlign: 'center' },
  emptyTitle: { fontSize: 24, fontWeight: '600', color: '#241c15', marginBottom: 8 },
  emptyBody: { fontSize: 15, color: '#5b5147', textAlign: 'center', marginBottom: 20 },
});
