"""Parsers for the official deprecation timetables of mobile ads SDKs.

Each parser takes page *text* (HTML flattened with `adsunset.text.flatten`)
and returns a list of entry dicts. Parsers never fetch, so tests run on
saved fixtures. `adsunset.build` does the fetching.

An entry covers one row of a vendor table, i.e. a *range* of SDK versions
(`min`..`max`, inclusive, with "x" as wildcard in `max`).
"""
import re
from datetime import date, datetime

MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]
MONTH_RE = "(?:" + "|".join(MONTHS) + ")"
# "June 30, 2026", the typo "June, 30 2023", "Q2 2029", "Prior to June 2022"
DATE_RE = (rf"(?:{MONTH_RE} \d{{1,2}}, \d{{4}}|{MONTH_RE}, \d{{1,2}} \d{{4}}"
           rf"|Q[1-4] \d{{4}}|Prior to {MONTH_RE} \d{{4}})")
VER = r"v?\d+(?:\.(?:\d+|x))*(?:\+\d+)?(?:-(?:alpha|beta))?"
RANGE_RE = rf"(?:{VER} - {VER}|{VER} and below|{VER})"
STATUS_RE = r"(?:Supported|Deprecated|Sunset)"
ROW = re.compile(rf"({RANGE_RE}) ({STATUS_RE}) ({DATE_RE}) ({DATE_RE}) ({DATE_RE})(?: (\d))?(?= |$)")


def parse_date(s):
    """-> (date or None, precision). Quarters map to the quarter's first day,
    so warnings fire early rather than late."""
    s = s.strip()
    m = re.fullmatch(r"Q([1-4]) (\d{4})", s)
    if m:
        return date(int(m[2]), 3 * int(m[1]) - 2, 1), "quarter"
    if s.startswith("Prior to"):
        return None, "unknown"
    m = re.fullmatch(rf"({MONTH_RE}), (\d{{1,2}}) (\d{{4}})", s)  # Google typo
    if m:
        s = f"{m[1]} {m[2]}, {m[3]}"
    return datetime.strptime(s, "%B %d, %Y").date(), "day"


def _norm(v):
    return v.lstrip("v")


def parse_range(r):
    """'v7.x.x - v19.x.x' -> ('7.x.x', '19.x.x'); 'v9.1.0 and below' -> ('0', '9.1.0')."""
    if r.endswith(" and below"):
        return "0", _norm(r[: -len(" and below")])
    if " - " in r:
        a, b = r.split(" - ")
        return _norm(a), _norm(b)
    return _norm(r), _norm(r)


def _iso(d):
    return d.isoformat() if d else None


# Package ids are what `adsunset.check` looks for in dependency files.
GOOGLE_SDKS = {
    "android": {
        "sdk": "Google Mobile Ads SDK (Android)",
        "url": "https://developers.google.com/admob/android/deprecation",
        "packages": ["maven:com.google.android.gms:play-services-ads",
                     "maven:com.google.android.gms:play-services-ads-lite"],
    },
    "android-next-gen": {
        "sdk": "GMA Next-Gen SDK (Android)",
        "url": "https://developers.google.com/admob/android/next-gen/deprecation",
        "packages": ["maven:com.google.android.libraries.ads.mobile.sdk:ads-mobile-sdk"],
    },
    "ios": {
        "sdk": "Google Mobile Ads SDK (iOS)",
        "url": "https://developers.google.com/admob/ios/deprecation",
        "packages": ["pod:Google-Mobile-Ads-SDK",
                     "spm:swift-package-manager-google-mobile-ads"],
    },
    "unity": {
        "sdk": "Google Mobile Ads Unity Plugin",
        "url": "https://developers.google.com/admob/unity/deprecation",
        "packages": ["upm:com.google.ads.mobile"],
    },
    "flutter": {
        "sdk": "Google Mobile Ads Flutter Plugin",
        "url": "https://developers.google.com/admob/flutter/deprecation",
        "packages": ["pub:google_mobile_ads"],
    },
    "cpp": {
        "sdk": "Google Mobile Ads C++ SDK",
        "url": "https://developers.google.com/admob/cpp/deprecation",
        "packages": [],
    },
}

FOOTNOTE = "Tentative quarter: Google announces the exact day two months ahead."


def google_table(key, text):
    meta = GOOGLE_SDKS[key]
    start = text.find("Timetable")
    if start < 0:
        raise ValueError(f"google/{key}: timetable not found")
    end = text.find("Differences between", start)
    chunk = text[start:end if end > 0 else start + 4000]
    out = []
    for rng, status, rel, dep, sun, _fn in ROW.findall(chunk):
        lo, hi = parse_range(rng)
        rd, _ = parse_date(rel)
        dd, dp = parse_date(dep)
        sd, sp = parse_date(sun)
        out.append({
            "vendor": "Google",
            "sdk": meta["sdk"],
            "key": key,
            "packages": meta["packages"],
            "label": rng,
            "min": lo,
            "max": hi,
            "status": status.lower(),
            "released": _iso(rd),
            "deprecated": _iso(dd),
            "deprecated_precision": dp,
            "sunset": _iso(sd),
            "sunset_precision": sp,
            "source": meta["url"],
            "note": ("At sunset, ad requests may return no fill with a 'version is sunset' error. "
                     + (FOOTNOTE if sp == "quarter" else "")).strip(),
        })
    if not out:
        raise ValueError(f"google/{key}: no rows parsed")
    return out


# Hand-kept entries: one-off shutdowns with no table to parse.
MANUAL = [
    {
        "vendor": "Unity",
        "sdk": "ironSource Ads SDK (iAds)",
        "key": "ironsource-ads",
        # The page says the ironSource adapter inside another mediation stack
        # stops too. These are the adapter packages of AdMob and AppLovin MAX.
        "packages": ["maven:com.google.ads.mediation:ironsource",
                     "pod:GoogleMobileAdsMediationIronSource",
                     "pub:gma_mediation_ironsource",
                     "upm:com.google.ads.mobile.mediation.ironsource",
                     "maven:com.applovin.mediation:ironsource-adapter",
                     "pod:AppLovinMediationIronSourceAdapter"],
        "label": "all versions",
        "min": "0",
        "max": "x",
        "status": "deprecated",
        "released": None,
        "deprecated": "2026-04-30",
        "deprecated_precision": "day",
        "sunset": "2026-12-31",
        "sunset_precision": "day",
        "source": "https://unity.com/products/ironsource-ads-sunset",
        "note": ("ironSource Exchange (iSX) shuts down and the iAds SDK stops delivering ads. "
                 "Direct demand already ended on 2026-04-30. Unity suggests moving to the Unity Ads SDK. "
                 "Announced 2026-11-16."),
    },
]
