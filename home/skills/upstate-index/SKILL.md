---
name: upstate-index
description: How to decide whether a stay is bookable direct, and how to store it without inventing anything.
---

# Reading a stay page

The index only holds places a person can book **direct**: the money does not pass through Airbnb, VRBO or Booking.com. Everything else is a lead, not a stay.

## The decision, in order

1. **Is it one place that rents to guests?** A house, cabin, cottage, inn, lodge, farm stay, glamping site, small motel. Not a property manager's catalogue of 40 homes, not a real-estate listing, not a for-sale sign, not a restaurant with rooms it does not rent.
2. **Can it be booked from this site?** Look for a booking engine, a "check availability" widget, a "book now" button, a rate table with nightly prices, a phone number to call, an email to write, or a request form. Any one of those is a direct path. Record which one in `evidence.direct`, quoting the page.
   - A page that only links out to Airbnb/VRBO/Booking.com and takes no booking itself is **rejected**: `--reject "only books through Airbnb"`.
   - A booking engine hosted by the property's own domain (OwnerRez, Lodgify, Beds24, Guesty, Square) still counts as direct; name it in `booking_platform`.
3. **Can you name a price?** Only if the page shows one. `price_min`/`price_max` are USD per night. "From $250" gives `price_min: 250`. "$1,800 a week" for a 7-night place is 257 a night; say so in `summary` only if the page says it is weekly. A page with no price is fine: leave both empty. Do not estimate from a similar place.
4. **What is actually said about it?** Amenities come from the fixed vocabulary and only when the page says them: `hot_tub sauna fireplace pets pool lake river hiking wifi kitchen ac ev`. "Wood stove" counts as `fireplace`. "Dogs welcome" counts as `pets`. A photo of a hot tub is not a sentence.
5. **What is it like in one line?** `summary` says what the place is (a 1970s A-frame on 4 acres above Phoenicia; a six-room inn with a bar). `why_good` says why someone would want it (a private stretch of the Esopus, a ten-minute walk to the trailhead). Both under 300 characters, plain.

## The store command is the check

    python -m upstate.store 42 --json '{"name": "...", ...}'

It reads the page you just read and checks:

- every quote in `evidence` appears in the page, word for word (it prints the one it could not find)
- every amenity you listed is said on the page
- prices are integers in a sane range, `kind` is in the list, and a direct booking has a URL, a site or a contact

When it prints `FAIL`, fix that field and store again. Do not argue with it by changing the quote into a paraphrase: find the sentence, or drop the claim.

## Rejects are data

`--reject "<one line>"` with the real reason. Useful ones: `only books through Airbnb`, `site did not load: http 403`, `javascript-only site, no text to read`, `property manager catalogue, not one home`, `for sale, not renting`, `no nightly rate found, weekly only`. A vague reject ("not good") teaches the next run nothing.

## Traps that cost the most

- **The booking widget is inside an iframe.** The text will not be in the page. If `python -m upstate.page <id>` has little text, the site is drawn by javascript: `mote see <url> /tmp/p42.png` then read the picture. If the picture shows a rate and a book button, that is evidence; quote what you can read in the picture in `evidence.direct`.
- **The homepage is a brand page, not the place.** For a group with several houses, the index entry is the one place whose URL you were given. Pick the one the URL names.
- **Seasonal closures** ("open May to October") belong in `season_note`, because a pick in January for a summer camp is a bad pick.
- **Minimum stays** ("two-night minimum", "weekly in summer") belong in `season_note` too.
- **Currency.** Anything not in USD: leave the price empty and say the currency in `summary`.
