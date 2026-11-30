# ads-sdk-sunset

When a version of the Google Mobile Ads SDK reaches its **sunset** date, your app keeps running but ad requests can come back as *no fill* with a "version is sunset" error. That means no ads and no revenue, and the app never crashes, so nobody notices. Google publishes the dates, but in a separate table for each platform (Android, iOS, Unity, Flutter, C++). The Unity and Flutter plugins also count as sunset as soon as their native Android or iOS SDK is.

This repo collects those tables every week into one open calendar:

- `calendar.ics`: subscribe from Google Calendar, Outlook or Apple Calendar. It has one event per deprecation date and one per sunset date.
- `data/sdks.json`: every row with its version range, status, dates, date precision and source URL.
- `data/status.json`: which sources were read correctly in the last run.

Coming next: a GitHub Action that reads `build.gradle`, `libs.versions.toml`, `Podfile.lock`, `pubspec.lock` and Unity's `Packages/manifest.json` and flags any ads SDK that is sunset or close to it.

## Sources

| SDK | Official timetable |
|---|---|
| Google Mobile Ads SDK (Android) | https://developers.google.com/admob/android/deprecation |
| GMA Next-Gen SDK (Android) | https://developers.google.com/admob/android/next-gen/deprecation |
| Google Mobile Ads SDK (iOS) | https://developers.google.com/admob/ios/deprecation |
| Unity plugin | https://developers.google.com/admob/unity/deprecation |
| Flutter plugin | https://developers.google.com/admob/flutter/deprecation |
| C++ SDK | https://developers.google.com/admob/cpp/deprecation |
| ironSource Ads SDK (shutdown 2026-12-31, kept by hand) | https://unity.com/products/ironsource-ads-sunset |

The Ad Manager pages carry the same tables as the AdMob ones, since it is the same SDK. A test checks that they still match.

Dates given as a quarter (`Q2 2029`) are stored as the first day of that quarter with `"sunset_precision": "quarter"`, so warnings come early rather than late. Google announces the exact day two months ahead.

## Run it

```sh
python3 -m adsunset.build            # fetch the live pages
python3 -m adsunset.build --offline  # use the saved fixtures
python3 -m pytest -q
```

No dependencies beyond the Python 3.10+ standard library (pytest for tests). If a page fails to parse, its previous rows are kept and the failure shows up in `data/status.json`.

This is not affiliated with Google or Unity. Always check the linked official page before acting on a date.

## License

MIT
