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


# IMA SDK (video ads). Google lists one deprecation date per release; after it
# "ad serving is not guaranteed", which is what a GMA *sunset* means, so the
# date is stored as `sunset` with `soft: True` (the check warns, never fails
# on it alone). The DAI pages carry the same table: same SDK, same packages.
IMA_SDKS = {
    "ima-android": {
        "sdk": "IMA SDK (Android)",
        "url": "https://developers.google.com/interactive-media-ads/docs/sdks/android/client-side/deprecation",
        "mirror": "https://developers.google.com/ad-manager/dynamic-ad-insertion/sdk/android/deprecation",
        "packages": ["maven:com.google.ads.interactivemedia.v3:interactivemedia"],
    },
    "ima-ios": {
        "sdk": "IMA SDK (iOS)",
        "url": "https://developers.google.com/interactive-media-ads/docs/sdks/ios/client-side/deprecation",
        "mirror": "https://developers.google.com/ad-manager/dynamic-ad-insertion/sdk/ios/deprecation",
        "packages": ["pod:GoogleAds-IMA-iOS-SDK",
                     "spm:swift-package-manager-google-interactive-media-ads-ios"],
    },
}

IMA_DATE_RE = rf"{MONTH_RE} \d{{1,2}}(?:st|nd|rd|th)?, \d{{4}}"
IMA_ROW = re.compile(rf"(\d+\.\d+(?:\.\d+)?) (?:-{{3,}}|({IMA_DATE_RE}))(?= |$)")
IMA_NOTE = ("Google calls this the deprecation date: after it, ad serving is not guaranteed "
            "and versions with crashing bugs get ad serving switched off. A version gets its "
            "date 12 months after the next one ships.")


def ima_table(key, text):
    meta = IMA_SDKS[key]
    start = text.find("SDK version Deprecation Date")
    if start < 0:
        raise ValueError(f"ima/{key}: timetable not found")
    end = text.find("Send feedback", start)
    chunk = text[start + len("SDK version Deprecation Date"):end if end > 0 else start + 6000]
    found = [(v, d) for v, d in IMA_ROW.findall(chunk)]
    if not found:
        raise ValueError(f"ima/{key}: no rows parsed")
    newest = max(found, key=lambda r: tuple(int(p) for p in r[0].split(".")))[0]
    # Each listed release covers itself; the highest patch of a minor also
    # covers unlisted patches after it (3.30.3 -> 3.30.x), and the lowest one
    # the patches before it (3.28.10 -> 3.28.0).
    by_minor = {}
    for v, _ in found:
        mm = ".".join(v.split(".")[:2])
        by_minor.setdefault(mm, []).append(v)
    out = []
    for v, d in found:
        mm = ".".join(v.split(".")[:2])
        key_t = lambda x: tuple(int(p) for p in x.split("."))
        top = max(by_minor[mm], key=key_t)
        lo = f"{mm}.0" if v == min(by_minor[mm], key=key_t) else v
        if v == newest:
            hi, label = "x", f"{v} and later"
        elif v == top:
            hi, label = f"{mm}.x", v
        else:
            hi, label = v, v
        sd = None
        if d:
            sd = datetime.strptime(re.sub(r"(\d)(st|nd|rd|th),", r"\1,", d), "%B %d, %Y").date()
        out.append({
            "vendor": "Google",
            "sdk": meta["sdk"],
            "key": key,
            "packages": meta["packages"],
            "label": label,
            "min": lo,
            "max": hi,
            "status": "supported" if sd is None else "deprecated",
            "released": None,
            "deprecated": None,
            "deprecated_precision": None,
            "sunset": _iso(sd),
            "sunset_precision": "day" if sd else None,
            "soft": True,
            "source": meta["url"],
            "note": IMA_NOTE if sd else "Latest release: no date until a newer one ships.",
        })
    return out
