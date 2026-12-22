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
| Android | `build.gradle`, `build.gradle.kts` (with `$variables` from `ext` or `gradle.properties`, and qualified literal `const val` pins from Kotlin objects in `buildSrc/src/main/kotlin`), `gradle/libs.versions.toml` |
| iOS | `Podfile.lock` (or `Podfile` when there is no lock), `Package.resolved` |
| Flutter | `pubspec.lock` (or `pubspec.yaml` when there is no lock) |
| Unity | `Packages/manifest.json` and the `*Dependencies.xml` files of the External Dependency Manager, which pin the native Android and iOS SDKs |

It knows the Google Mobile Ads SDK for Android (classic and Next-Gen), iOS (CocoaPods and SwiftPM), the Unity and Flutter plugins, the IMA SDK for video ads (Android and iOS), and the ironSource mediation adapters of AdMob and AppLovin MAX, which stop serving ads with ironSource Ads on 2026-12-31.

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
| IMA SDK for Android (video ads, client-side and DAI) | https://developers.google.com/interactive-media-ads/docs/sdks/android/client-side/deprecation |
| IMA SDK for iOS (video ads, client-side and DAI) | https://developers.google.com/interactive-media-ads/docs/sdks/ios/client-side/deprecation |
| ironSource Ads SDK (shutdown 2026-12-31, kept by hand) | https://unity.com/products/ironsource-ads-sunset |

The Ad Manager pages carry the same tables as the AdMob ones, since it is the same SDK. A test checks that they still match.

The IMA pages work differently: one date per release, and after it "ad serving is not guaranteed" and a version with crashing bugs can have ad serving switched off. That is what a GMA sunset means, so the date goes in `sunset` with `"soft": true`. The check warns on it but never fails the build on it. Each listed release also covers the unlisted patches of its minor version (`3.28.10` covers `3.28.0` to `3.28.x`). The DAI pages carry the same tables and a test checks that they still match. The Android page lists `3.35.0` with a 2024 date, older than `3.34.0`; that is how Google publishes it.

Dates given as a quarter (`Q2 2029`) are stored as the first day of that quarter with `"sunset_precision": "quarter"`, so warnings come early rather than late. Google announces the exact day two months ahead.

## Not covered (yet)

Checked on 2026-11-30. None of these publishes a per-version end-of-support table, so there is nothing to parse:

| SDK | What exists |
|---|---|
| AppLovin MAX | No minimum version or end-of-support date in the docs; adapters only state the SDK they were built against. |
| Unity Ads | An [API deprecation policy](https://docs.unity.com/ads/APIDeprecation.htm) since 4.0.0: end-of-life dates go in the changelog, one by one. |
| Meta Audience Network | No public schedule. Old SDKs get a "version no longer supported" error on ad requests, with no date announced. |
| Mintegral, Pangle | Minimum adapter versions for bidding in the mediation guides, no end-of-support dates. |
| IMA SDK for tvOS, HTML5 | tvOS v4 replaced the v1 client-side and v3 DAI SDKs, with no dates. HTML5 has a single always-latest version. |

If one of them starts publishing dates, an issue with the link is welcome.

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
