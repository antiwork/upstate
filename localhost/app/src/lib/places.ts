// An address a person adds in the app. It is not a record: the server keeps it, and the crawl of the region reads it
// next, so the extractor still writes every record and still quotes the page it read.
import { call } from './api';

export type Kept = { status: 'added' | 'known'; url: string };

/** The server answers 202 for a new address and 200 for one the queue has already; it refuses with a message otherwise. */
export function addPlace(url: string): Promise<Kept> {
  return call<Kept>('POST', '/v1/places', { url });
}
