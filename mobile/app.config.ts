import type { ExpoConfig } from 'expo/config';

const config: ExpoConfig = {
  name: 'Upstate',
  slug: 'upstate',
  scheme: 'upstate',
  version: '0.1.0',
  orientation: 'portrait',
  userInterfaceStyle: 'light',
  backgroundColor: '#faf6ef',
  icon: './assets/icon.png',
  ios: {
    bundleIdentifier: 'com.gumroad.upstate',
    buildNumber: '1',
    supportsTablet: true,
    infoPlist: {
      ITSAppUsesNonExemptEncryption: false,
    },
  },
  android: {
    package: 'com.gumroad.upstate',
    versionCode: 1,
    adaptiveIcon: { foregroundImage: './assets/icon.png', backgroundColor: '#faf6ef' },
  },
  extra: {
    apiBase: process.env.EXPO_PUBLIC_API_BASE ?? 'http://127.0.0.1:8089',
    userId: process.env.EXPO_PUBLIC_USER_ID ?? '1',
  },
};

export default config;
