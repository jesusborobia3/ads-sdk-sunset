# Good first issues (to open at launch)

## 1. Recognise the ironSource Ads SDK package itself

The ironSource row covers the AdMob and AppLovin MAX mediation adapters, but the sunset page
doesn't name the package of the ironSource Ads SDK (iAds) itself. Find its Maven, CocoaPods
and UPM identifiers in Unity's docs, add them to the `packages` of the `ironsource-ads` row in
`adsunset/sources.py`, and add a sample under `tests/sample_repos/`.

## 2. IMA SDK for tvOS

tvOS v4 replaced the v1 client-side and v3 DAI SDKs, but Google publishes no deprecation table
for tvOS. If you find official dates (release notes, a migration guide with a deadline), add a
hand-kept row with the source URL. If there are none, comment with what you checked and we
close it.

## 3. AppLovin MAX: watch for an end-of-support table

AppLovin publishes no minimum SDK version or end-of-support date. If you know of an official
page, changelog line or email to publishers that sets one, link it here so it can be parsed or
kept by hand.

## 4. Unity Ads: collect the end-of-life dates from the changelog

Unity Ads has an [API deprecation policy](https://docs.unity.com/ads/APIDeprecation.htm) since
4.0.0, and end-of-life dates go in the changelog entry by entry. Collect them into a hand-kept
`data/manual/unity-ads.csv` (version, deprecated, sunset, source URL) that `adsunset.build`
merges, with a test.

## 5. Meta Audience Network: document the "version no longer supported" error

Old Audience Network SDKs get an error on ad requests, with no date announced. If you have hit
it, share the SDK version, the date and the error text. With enough reports we can add a
`precision: "unscheduled"` row so the check at least flags very old versions.

## 6. Read `gradle/libs.versions.toml` bundles and `buildSrc` constants

`adsunset/check.py` resolves `version.ref` in version catalogs and `$variables` from `ext` and
`gradle.properties`. It doesn't follow constants defined in `buildSrc/` (for example
`Versions.playServicesAds`). Add that, with a sample repo and a test.
