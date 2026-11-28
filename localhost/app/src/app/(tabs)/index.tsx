import { StyleSheet, View } from 'react-native';

import { Card } from '../../components/Card';
import { Empty, Page, Title } from '../../components/Page';
import { nights as stay, weekendSpan } from '../../lib/format';
import { useStore } from '../../lib/store';
import { useWide } from '../../lib/theme';

export default function Picks() {
  const wide = useWide();
  const { state, picks } = useStore();
  const { weekend, nights } = state.display ?? {};
  if (!picks.length) {
    return (
      <Page tab>
        <Title title="Picks" />
        <Empty icon="home-outline" title="No picks yet" />
      </Page>
    );
  }
  return (
    <Page tab>
      <Title title="Picks" note={weekend ? `${weekendSpan(weekend, nights ?? 2)} · ${stay(nights ?? 2)}` : undefined} />
      <View style={wide ? styles.grid : styles.list}>
        {picks.map(([slug, pick]) => (
          <View key={slug} style={wide ? styles.cell : undefined}>
            <Card slug={slug} pick={pick} arrows={wide} />
          </View>
        ))}
      </View>
    </Page>
  );
}

const styles = StyleSheet.create({
  list: { gap: 20 },
  grid: { flexDirection: 'row', flexWrap: 'wrap', gap: 24, alignItems: 'flex-start' },
  cell: { flexGrow: 1, flexBasis: 300, maxWidth: 420 },
});
