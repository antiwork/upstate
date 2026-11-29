// Passkeys, in a browser. The server's options come as JSON, with their bytes in base64url; they become the browser's
// own objects, and what the browser makes of them goes back as JSON. The phone app has none of its own yet.
import { Platform } from 'react-native';

export const passkeysWork =
  Platform.OS === 'web' && typeof window !== 'undefined' && typeof window.PublicKeyCredential === 'function' && Boolean(navigator.credentials);

/** base64url to bytes, and back. */
function bytes(text: string): ArrayBuffer {
  const plain = atob(text.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (text.length % 4)) % 4));
  const out = new Uint8Array(plain.length);
  for (let i = 0; i < plain.length; i++) out[i] = plain.charCodeAt(i);
  return out.buffer;
}

function text(data: ArrayBuffer): string {
  const all = new Uint8Array(data);
  let plain = '';
  for (let i = 0; i < all.length; i++) plain += String.fromCharCode(all[i]);
  return btoa(plain).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

type Listed = { id: string; type: 'public-key'; transports?: AuthenticatorTransport[] };
/** The options of the browser's own types, as JSON carries them: each run of bytes is a string. */
export type MakeOptions = Omit<PublicKeyCredentialCreationOptions, 'challenge' | 'user' | 'excludeCredentials'> & {
  challenge: string;
  user: Omit<PublicKeyCredentialUserEntity, 'id'> & { id: string };
  excludeCredentials?: Listed[];
};
export type UseOptions = Omit<PublicKeyCredentialRequestOptions, 'challenge' | 'allowCredentials'> & { challenge: string; allowCredentials?: Listed[] };

const listed = (keys?: Listed[]) => keys?.map((key) => ({ ...key, id: bytes(key.id) }));

/** Make a passkey on this device, for the account that is signed in. */
export async function newPasskey(options: MakeOptions) {
  const made = (await navigator.credentials.create({
    publicKey: { ...options, challenge: bytes(options.challenge), user: { ...options.user, id: bytes(options.user.id) }, excludeCredentials: listed(options.excludeCredentials) },
  })) as PublicKeyCredential | null;
  if (!made) throw new Error('No passkey was made.');
  const response = made.response as AuthenticatorAttestationResponse;
  return {
    id: made.id,
    rawId: text(made.rawId),
    type: made.type,
    response: {
      clientDataJSON: text(response.clientDataJSON),
      attestationObject: text(response.attestationObject),
      transports: response.getTransports?.() ?? [],
    },
    clientExtensionResults: made.getClientExtensionResults(),
    authenticatorAttachment: made.authenticatorAttachment ?? undefined,
  };
}

/** Sign the server's challenge with a passkey that the person picks: the passkey says whose account it is. */
export async function signWithPasskey(options: UseOptions) {
  const used = (await navigator.credentials.get({
    publicKey: { ...options, challenge: bytes(options.challenge), allowCredentials: listed(options.allowCredentials) },
  })) as PublicKeyCredential | null;
  if (!used) throw new Error('No passkey was picked.');
  const response = used.response as AuthenticatorAssertionResponse;
  return {
    id: used.id,
    rawId: text(used.rawId),
    type: used.type,
    response: {
      clientDataJSON: text(response.clientDataJSON),
      authenticatorData: text(response.authenticatorData),
      signature: text(response.signature),
      userHandle: response.userHandle ? text(response.userHandle) : null,
    },
    clientExtensionResults: used.getClientExtensionResults(),
    authenticatorAttachment: used.authenticatorAttachment ?? undefined,
  };
}

/** What to say when a passkey did not come: nothing, when the person closed the browser's sheet. By name, as a
 *  browser's DOMException is not always an Error. */
export function passkeyProblem(e: unknown) {
  const { name = '', message = '' } = (typeof e === 'object' && e ? e : {}) as { name?: string; message?: string };
  if (name === 'NotAllowedError' || name === 'AbortError') return '';
  if (name === 'InvalidStateError') return 'This device has a passkey for this account already.';
  return message || 'That did not work. Try again.';
}
