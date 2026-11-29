import Ionicons from '@expo/vector-icons/Ionicons';
import { Tabs } from 'expo-router';
import { NativeTabs } from 'expo-router/native-tabs';
import { Platform } from 'react-native';

import { shadow, useTheme } from '../../lib/theme';

/** On a phone, the tab bar of the system itself: on an iPhone it is the phone's own bar, drawn and animated by iOS. */
function SystemTabs() {
  const theme = useTheme();
  const ios = Platform.OS === 'ios';
  return (
    <NativeTabs tintColor={theme.tint} backgroundColor={ios ? undefined : theme.card}>
      <NativeTabs.Trigger name="index">
        {ios ? (
          <NativeTabs.Trigger.Icon sf={{ default: 'house', selected: 'house.fill' }} />
        ) : (
          <NativeTabs.Trigger.Icon src={<NativeTabs.Trigger.VectorIcon family={Ionicons} name="home" />} />
        )}
        <NativeTabs.Trigger.Label>Picks</NativeTabs.Trigger.Label>
      </NativeTabs.Trigger>
      <NativeTabs.Trigger name="saved">
        {ios ? (
          <NativeTabs.Trigger.Icon sf={{ default: 'heart', selected: 'heart.fill' }} />
        ) : (
          <NativeTabs.Trigger.Icon src={<NativeTabs.Trigger.VectorIcon family={Ionicons} name="heart" />} />
        )}
        <NativeTabs.Trigger.Label>Saved</NativeTabs.Trigger.Label>
      </NativeTabs.Trigger>
      <NativeTabs.Trigger name="account">
        {ios ? (
          <NativeTabs.Trigger.Icon sf={{ default: 'person.crop.circle', selected: 'person.crop.circle.fill' }} />
        ) : (
          <NativeTabs.Trigger.Icon src={<NativeTabs.Trigger.VectorIcon family={Ionicons} name="person-circle" />} />
        )}
        <NativeTabs.Trigger.Label>Account</NativeTabs.Trigger.Label>
      </NativeTabs.Trigger>
    </NativeTabs>
  );
}

/** In a browser there is no system bar to borrow, so one is drawn to match. */
function DrawnTabs() {
  const theme = useTheme();
  const icon = (on: keyof typeof Ionicons.glyphMap, off: keyof typeof Ionicons.glyphMap) =>
    function TabIcon({ focused }: { focused: boolean }) {
      return <Ionicons name={focused ? on : off} size={24} color={focused ? theme.tint : theme.tertiary} />;
    };
  return (
    <Tabs
      screenOptions={{
        headerShown: false,
        sceneStyle: { backgroundColor: theme.ground },
        tabBarStyle: { backgroundColor: theme.card, borderTopWidth: 0, ...shadow.bar },
        tabBarActiveTintColor: theme.tint,
        tabBarInactiveTintColor: theme.tertiary,
        tabBarLabelStyle: { fontSize: 10, fontWeight: '500' },
      }}>
      <Tabs.Screen name="index" options={{ title: 'Picks', tabBarIcon: icon('home', 'home-outline') }} />
      <Tabs.Screen name="saved" options={{ title: 'Saved', tabBarIcon: icon('heart', 'heart-outline') }} />
      <Tabs.Screen name="account" options={{ title: 'Account', tabBarIcon: icon('person-circle', 'person-circle-outline') }} />
    </Tabs>
  );
}

export default function TabsLayout() {
  return Platform.OS === 'web' ? <DrawnTabs /> : <SystemTabs />;
}
