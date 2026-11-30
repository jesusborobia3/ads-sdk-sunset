# ads-sdk-sunset

When a version of the Google Mobile Ads SDK reaches its **sunset** date, your app keeps running but ad requests can come back as *no fill* with a "version is sunset" error. That means no ads and no revenue, and the app never crashes, so nobody notices. Google publishes the dates, but in a separate table for each platform (Android, iOS, Unity, Flutter, C++). The Unity and Flutter plugins also count as sunset as soon as their native Android or iOS SDK is.

This repo collects those tables every week into one open calendar:

- `calendar.ics`: subscribe from Google Calendar, Outlook or Apple Calendar. It has one event per deprecation date and one per sunset date.
- `data/sdks.json`: every row with its version range, status, dates, date precision and source URL.
- `data/status.json`: which sources were read correctly in the last run.
- A web page with the next sunset per SDK, one `.ics` per SDK and an RSS feed that gets an item each time a sunset date appears or changes: https://jesusborobia3.github.io/ads-sdk-sunset/

`weekly.yml` reads the pages every Monday and commits the changes; `pages.yml` rebuilds the site on every push.

## GitHub Action

`ads-sunset-check` reads the files where your app pins its ads SDK and leaves an annotation on the exact line of any version that is sunset or close to it:

| Platform | Files |
|---|---|
| Android | `build.gradle`, `build.gradle.kts` (with `$variables` from `ext` or `gradle.properties`), `gradle/libs.versions.toml` |
| iOS | `Podfile.lock` (or `Podfile` when there is no lock), `Package.resolved` |
| Flutter | `pubspec.lock` (or `pubspec.yaml` when there is no lock) |
| Unity | `Packages/manifest.json` and the `*Dependencies.xml` files of the External Dependency Manager, which pin the native Android and iOS SDKs |

It knows the Google Mobile Ads SDK for Android (classic and Next-Gen), iOS (CocoaPods and SwiftPM), the Unity and Flutter plugins, and the ironSource mediation adapters of AdMob and AppLovin MAX, which stop serving ads with ironSource Ads on 2026-12-31.

```yaml
on:
  schedule: [{cron: "0 6 * * 1"}]
  pull_request:
jobs:
  ads-sunset:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: jesusborobia3/ads-sdk-sunset@main
        with:
          warn-days: "180"   # warning when the sunset is this close
          fail-days: "0"     # fail once a version is sunset; -1 never fails
```

Outputs: `found`, `errors` and `warnings`. It also writes a table to the job summary. Locally:

```sh
python3 adsunset/check.py path/to/app --warn-days 180 --fail-days -1
```

A version that is not pinned (`+`, no version in the `Podfile`) is reported as a notice, because it cannot be checked.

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
python3 -m adsunset.site .           # build site/ from data/
python3 -m pytest -q
```

`tests/sample_repos/` has small Android, iOS, Flutter and Unity projects. The tests and `action-test.yml` run the check against them.

No dependencies beyond the Python 3.10+ standard library (pytest for tests). If a page fails to parse, its previous rows are kept and the failure shows up in `data/status.json`.

This is not affiliated with Google or Unity. Always check the linked official page before acting on a date.

## License

MIT
