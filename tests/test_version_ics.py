from adsunset import ics
from adsunset.build import collect
from adsunset.version import find_entry, in_range


def test_in_range_wildcards():
    assert in_range("22.6.0", "22.x.x", "22.x.x")
    assert not in_range("23.0.0", "22.x.x", "22.x.x")
    assert in_range("19.8.0", "7.x.x", "19.x.x")
    assert in_range("7.0.0", "7.x.x", "19.x.x")
    assert not in_range("6.9.0", "7.x.x", "19.x.x")


def test_in_range_bounds_and_short_versions():
    assert in_range("10.7.0", "10.0.0", "10.7.0")
    assert not in_range("10.7.1", "10.0.0", "10.7.0")
    assert in_range("9", "0", "9.1.0")
    assert in_range("8.3", "8.0.0", "9.x.x")
    assert in_range("9.0.0", "8.0.0", "9.x.x")


def test_in_range_prerelease_tags():
    assert in_range("0.14.0-beta02", "0.x.x-beta", "0.x.x-beta")
    assert not in_range("0.14.0-alpha01", "0.x.x-beta", "0.x.x-beta")
    assert not in_range("1.0.0", "0.x.x-beta", "0.x.x-beta")
    assert in_range("0.12.2+1", "0.0.1", "0.12.2+1")


def test_in_range_rejects_non_versions():
    assert not in_range("$adsVersion", "0", "x")
    assert not in_range("latest", "0", "x")


def test_find_entry_real_tables():
    entries, _ = collect(offline=True)
    assert find_entry(entries, "android", "22.6.0")["status"] == "sunset"
    assert find_entry(entries, "android", "24.1.0")["sunset"] == "2028-06-30"
    assert find_entry(entries, "flutter", "5.2.0")["label"] == "5.0.0 - 5.3.1"
    assert find_entry(entries, "unity", "10.3.0")["label"] == "v10.0.0 - 10.7.0"
    assert find_entry(entries, "android", "99.0.0") is None


def test_ics_has_both_kinds_and_is_folded():
    entries, _ = collect(offline=True)
    out = ics.render(entries)
    assert out.startswith("BEGIN:VCALENDAR\r\n") and out.endswith("END:VCALENDAR\r\n")
    assert "ironsource-ads-all-versions-sunset@ads-sdk-sunset" in out
    assert "DTSTART;VALUE=DATE:20261231" in out
    assert "STATUS:TENTATIVE" in out  # quarter dates
    assert all(len(l.encode()) <= 75 for l in out.split("\r\n"))
    uids = [l for l in out.split("\r\n") if l.startswith("UID:")]
    assert len(uids) == len(set(uids))
