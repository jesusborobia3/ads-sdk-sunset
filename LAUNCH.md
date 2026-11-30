# Launch checklist

Target: public repo `ads-sdk-sunset` on the project's GitHub account, site on GitHub Pages
(`https://<account>.github.io/ads-sdk-sunset/`).

## Before the first push

- [x] `python3 -m pytest -q` green (66 tests).
- [x] `data/sdks.json` rebuilt from the official pages on 2026-11-30; all 9 sources `ok` in `data/status.json`.

## Publish

1. Create the public repo with the API (`POST /user/repos`), push `main`.
2. Pages: source **GitHub Actions** (`POST /repos/{owner}/{repo}/pages` with `build_type: workflow`).
3. The push runs `pages.yml` (tests, site build, deploy) and `action-test.yml` (the action on the sample repos).
   `weekly.yml` runs on Mondays at 06:47 UTC.
4. `curl -sI` on the Pages URL, `calendar.ics`, `feed.xml` and one `ics/<sdk>.ics` returns 200.
5. Open the issues in `ISSUES.md` with the label `good first issue`.

## Repo settings

- Description: "Sunset dates of the Google Mobile Ads SDK (Android, iOS, Unity, Flutter, C++), the IMA video SDK and ironSource Ads, as ICS, JSON and RSS. Plus a GitHub Action that flags the pinned SDK in Gradle, CocoaPods, SwiftPM, pubspec and Unity."
- Topics: `admob`, `google-mobile-ads`, `ironsource`, `unity`, `flutter`, `deprecation`, `github-actions`, `ical`, `open-data`.
- Website: the Pages URL.

## Facts for posts (data read 2026-11-30)

- 160 rows from 9 sources: 6 Google Mobile Ads tables, 2 IMA tables and ironSource by hand.
- ironSource Ads stops serving on 2026-12-31. The AdMob and AppLovin MAX ironSource adapters stop with it.
- GMA Android v22 and iOS v10 have been sunset since 2026-06-30; iOS v11, Unity v9 and Flutter 5.x go in Q2 2027;
  Android v23 on 2027-06-30.
- After a sunset the app keeps working and ad requests come back as no fill. No crash, nothing in the crash reports.
- The Unity and Flutter plugins count as sunset as soon as their native SDK is, which is a cross-check people skip.
- The action reads Gradle (with variables and version catalogs), Podfile(.lock), Package.resolved, pubspec and Unity
  (manifest and EDM XML) and annotates the line. No network calls.
- Not covered: AppLovin MAX, Unity Ads, Meta Audience Network, Mintegral and Pangle publish no per-version dates.
