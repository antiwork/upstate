import Constants from 'expo-constants';
import * as Device from 'expo-device';
import * as Notifications from 'expo-notifications';
import { router } from 'expo-router';
import { useEffect } from 'react';
import { Platform } from 'react-native';

import { useStore } from './store';

if (Platform.OS !== 'web') {
  Notifications.setNotificationHandler({
    handleNotification: async () => ({ shouldShowBanner: true, shouldShowList: true, shouldPlaySound: false, shouldSetBadge: false }),
  });
}

let mine = ''; // this phone's token, once it is known

/** This phone's push token, or '' when it has none or it is not known yet. */
export const thisPhonesToken = () => mine;

/** The Expo push token of this phone, or '' when there is none: the web, a simulator, or a person who said no. */
async function pushToken() {
  if (Platform.OS === 'web' || !Device.isDevice) return '';
  if (Platform.OS === 'android') {
    await Notifications.setNotificationChannelAsync('picks', { name: 'Monthly picks', importance: Notifications.AndroidImportance.DEFAULT });
  }
  let { status } = await Notifications.getPermissionsAsync();
  if (status !== 'granted') ({ status } = await Notifications.requestPermissionsAsync());
  if (status !== 'granted') return '';
  const projectId = Constants.expoConfig?.extra?.eas?.projectId ?? Constants.easConfig?.projectId;
  mine = (await Notifications.getExpoPushTokenAsync(projectId ? { projectId } : undefined)).data;
  return mine;
}

/** Write this phone's push token into the app's part of the state of the account that is signed in, where its picks
 *  agent reads it, and open Picks on a tap. */
export function Push() {
  usePush();
  return null;
}

function usePush() {
  const { loaded, state, setPushToken } = useStore();
  const known = state.client?.push_token;
  useEffect(() => {
    if (!loaded) return;
    pushToken().then(
      (token) => token && token !== known && setPushToken(token),
      () => {}, // no token is no push, and the app works without it
    );
  }, [loaded, known, setPushToken]);

  useEffect(() => {
    if (Platform.OS === 'web') return;
    const tapped = Notifications.addNotificationResponseReceivedListener(() => router.navigate('/'));
    return () => tapped.remove();
  }, []);
}
