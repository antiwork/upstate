import { Ionicons } from '@expo/vector-icons';
import { useRef, useState, type ComponentRef } from 'react';
import { Animated, Platform, Pressable, ScrollView, StyleSheet, Text, View, type LayoutChangeEvent } from 'react-native';

import { shadow, type, useTheme } from '../lib/theme';

/** A photo that comes in softly when it has loaded, so a slow one does not pop. */
function Photo({ uri, width, height, label }: { uri: string; width: number; height?: number; label: string }) {
  const opacity = useRef(new Animated.Value(0)).current;
  const show = () => Animated.timing(opacity, { toValue: 1, duration: 260, useNativeDriver: Platform.OS !== 'web' }).start();
  return <Animated.Image source={{ uri }} onLoad={show} style={{ width, height, opacity }} resizeMode="cover" accessibilityLabel={label} />;
}

/**
 * The photos of a house, one at a time, swiped sideways. Dots at the foot say which one is showing; with `count`
 * a small plate says it in numbers. With a mouse there are two arrows.
 */
export function Photos({ photos, name, aspect = 4 / 3, arrows = false, count = false }: { photos: string[]; name: string; aspect?: number; arrows?: boolean; count?: boolean }) {
  const theme = useTheme();
  const scroll = useRef<ComponentRef<typeof ScrollView>>(null);
  const [width, setWidth] = useState(0);
  const [index, setIndex] = useState(0);
  const onLayout = (e: LayoutChangeEvent) => setWidth(Math.round(e.nativeEvent.layout.width));
  const height = width ? Math.round(width / aspect) : undefined;
  const go = (to: number) => scroll.current?.scrollTo({ x: Math.max(0, Math.min(photos.length - 1, to)) * width, animated: true });

  if (!photos.length) {
    return (
      <View style={[styles.none, { aspectRatio: aspect, backgroundColor: theme.fill }]}>
        <Ionicons name="image-outline" size={36} color={theme.tertiary} />
      </View>
    );
  }
  return (
    <View onLayout={onLayout} style={{ aspectRatio: aspect, backgroundColor: theme.fill, overflow: 'hidden' }}>
      {width > 0 && (
        <ScrollView
          ref={scroll}
          horizontal
          pagingEnabled
          showsHorizontalScrollIndicator={false}
          scrollEventThrottle={32}
          onScroll={(e) => setIndex(Math.round(e.nativeEvent.contentOffset.x / width))}>
          {photos.map((uri, i) => (
            <Photo key={uri} uri={uri} width={width} height={height} label={`${name}, photo ${i + 1} of ${photos.length}`} />
          ))}
        </ScrollView>
      )}
      {photos.length > 1 && (
        <>
          {arrows && index > 0 && (
            <Pressable accessibilityRole="button" accessibilityLabel="Previous photo" onPress={() => go(index - 1)} style={[styles.arrow, styles.left, shadow.float]}>
              <Ionicons name="chevron-back" size={16} color="#221F1A" />
            </Pressable>
          )}
          {arrows && index < photos.length - 1 && (
            <Pressable accessibilityRole="button" accessibilityLabel="Next photo" onPress={() => go(index + 1)} style={[styles.arrow, styles.right, shadow.float]}>
              <Ionicons name="chevron-forward" size={16} color="#221F1A" />
            </Pressable>
          )}
          {count ? (
            <View style={styles.plate} pointerEvents="none">
              <Text style={[type.caption, styles.plateText]}>
                {Math.min(index + 1, photos.length)} / {photos.length}
              </Text>
            </View>
          ) : (
            <View style={styles.dots} pointerEvents="none">
              {photos.map((uri, i) => (
                <View key={uri} style={[styles.dot, i === index ? styles.on : styles.off]} />
              ))}
            </View>
          )}
        </>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  none: { alignItems: 'center', justifyContent: 'center' },
  dots: { position: 'absolute', left: 0, right: 0, bottom: 12, flexDirection: 'row', gap: 5, justifyContent: 'center', alignItems: 'center' },
  dot: { borderRadius: 4, backgroundColor: '#FFFFFF', boxShadow: '0 0 3px rgba(0,0,0,0.35)' },
  on: { width: 7, height: 7 },
  off: { width: 6, height: 6, opacity: 0.6 },
  plate: { position: 'absolute', right: 14, bottom: 14, paddingHorizontal: 9, paddingVertical: 4, borderRadius: 6, backgroundColor: 'rgba(20,16,10,0.62)' },
  plateText: { color: '#FFFFFF', fontVariant: ['tabular-nums'] },
  arrow: { position: 'absolute', top: '50%', marginTop: -16, width: 32, height: 32, borderRadius: 16, alignItems: 'center', justifyContent: 'center', backgroundColor: 'rgba(255,255,255,0.94)' },
  left: { left: 12 },
  right: { right: 12 },
});
