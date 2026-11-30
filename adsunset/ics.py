"""Render entries as an iCalendar feed (RFC 5545): one all-day event per
sunset and one per deprecation date."""
from datetime import date, timedelta

PRODID = "-//ads-sdk-sunset//EN"


def _esc(s):
    return (s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
            .replace("\n", "\\n"))


def _fold(line):
    out = []
    b = line.encode("utf-8")
    while len(b) > 75:
        cut = 75
        while (b[cut] & 0xC0) == 0x80:
            cut -= 1
        out.append(b[:cut].decode())
        b = b" " + b[cut:]
    out.append(b.decode())
    return "\r\n".join(out)


def uid(e, kind):
    return (f"{e['key']}-{e['label']}-{kind}".lower().replace(" ", "-")
            + "@ads-sdk-sunset")


def _event(e, kind, stamp):
    d = date.fromisoformat(e[kind])
    prec = e[f"{kind}_precision"]
    tentative = prec == "quarter"
    what = "sunset (ads at risk of no fill)" if kind == "sunset" else "deprecated"
    if kind == "sunset" and e.get("soft"):
        what = "deprecated (ad serving no longer guaranteed)"
    summary = f"{e['sdk']} {e['label']} {what}" + (" - some day this quarter" if tentative else "")
    desc = (f"{e['sdk']} {e['label']}: {kind} on {e[kind]}"
            + (" or later in that quarter" if tentative else "") + ". "
            + (e.get("note") or "") + f" Source: {e['source']}")
    return ["BEGIN:VEVENT", f"UID:{uid(e, kind)}", f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{d:%Y%m%d}",
            f"DTEND;VALUE=DATE:{d + timedelta(days=1):%Y%m%d}",
            f"SUMMARY:{_esc(summary)}", f"DESCRIPTION:{_esc(desc.strip())}",
            f"URL:{e['source']}",
            "STATUS:TENTATIVE" if tentative else "STATUS:CONFIRMED",
            "TRANSP:TRANSPARENT", "END:VEVENT"]


def render(entries, stamp="20260101T000000Z", name="Mobile ads SDK sunsets"):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", f"PRODID:{PRODID}", "CALSCALE:GREGORIAN",
             f"X-WR-CALNAME:{_esc(name)}", "REFRESH-INTERVAL;VALUE=DURATION:P1D"]
    for e in entries:
        for kind in ("deprecated", "sunset"):
            if e.get(kind):
                lines += _event(e, kind, stamp)
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(l) for l in lines) + "\r\n"
