import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';

import { usePush } from '../lib/push';
import { StoreProvider } from '../lib/store';
import { useTheme } from '../lib/theme';

function Screens() {
  const theme = useTheme();
  usePush();
  return (
    // No bar at the top of any screen: a house's own page puts its way back on the photo.
    <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: theme.ground } }}>
      <Stack.Screen name="(tabs)" />
      <Stack.Screen name="property/[slug]" />
    </Stack>
  );
}

export default function Layout() {
  return (
    <StoreProvider>
      <StatusBar style="auto" />
      <Screens />
    </StoreProvider>
  );
}
