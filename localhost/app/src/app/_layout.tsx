import { Stack } from 'expo-router';
import { StatusBar } from 'expo-status-bar';
import { StyleSheet, Text, View } from 'react-native';

import { AccountProvider, useAccount } from '../lib/account';
import { Push } from '../lib/push';
import { StoreProvider } from '../lib/store';
import { type, useTheme } from '../lib/theme';

function Screens() {
  const theme = useTheme();
  const { account, problem } = useAccount();
  // Until the server says who is signed in, the ground alone: no page of the waitlist that flashes by, and a link to a
  // house still opens the house. Signed out, a link to any other screen lands on the waitlist's; signed in, on the picks.
  if (account === undefined) {
    return (
      <View style={[styles.wait, { backgroundColor: theme.ground }]}>
        {problem ? <Text style={[type.subhead, { color: theme.secondary }]}>{problem}</Text> : null}
      </View>
    );
  }
  return (
    <>
      {account && <Push />}
      {/* No bar at the top of any screen: a house's own page puts its way back on the photo. */}
      <Stack screenOptions={{ headerShown: false, contentStyle: { backgroundColor: theme.ground } }}>
        <Stack.Protected guard={account !== null} redirectTo="/welcome">
          <Stack.Screen name="(tabs)" />
          <Stack.Screen name="property/[slug]" />
        </Stack.Protected>
        <Stack.Protected guard={account === null} redirectTo="/">
          <Stack.Screen name="welcome" />
          <Stack.Screen name="sign-in" />
          <Stack.Screen name="join" />
        </Stack.Protected>
      </Stack>
    </>
  );
}

export default function Layout() {
  return (
    <AccountProvider>
      <StoreProvider>
        <StatusBar style="auto" />
        <Screens />
      </StoreProvider>
    </AccountProvider>
  );
}

const styles = StyleSheet.create({
  wait: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24 },
});
