import { Platform } from 'react-native';

/** The name people see. The site is Localhost; the store apps ship as Upstate (Sahil, 2026-12-04). */
export const NAME = Platform.OS === 'web' ? 'Localhost' : 'Upstate';
