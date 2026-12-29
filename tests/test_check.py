import json
from datetime import date
from pathlib import Path

import pytest

from adsunset import check

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "tests" / "sample_repos"
TODAY = date(2026, 11, 30)


@pytest.fixture(scope="module")
def rows():
    return json.loads((ROOT / "data" / "sdks.json").read_text("utf-8"))


@pytest.fixture(scope="module")
def findings(rows):
    packages = {p for r in rows for p in r.get("packages") or []}
    return check.assess(check.scan(SAMPLES, packages), rows, TODAY)


def pick(findings, file, line):
    hits = [f for f in findings if f["file"] == file and f["line"] == line]
    assert len(hits) == 1, (file, line, hits)
    return hits[0]


@pytest.mark.parametrize("raw,want", [
    ("^5.1.0", "5.1.0"), ("~> 11.2", "11.2"), ("[23.0.0]", "23.0.0"), ("[22.0.0, 23.0.0)", "22.0.0"),
    ("23.+", "23"), ("+", None), ("latest.release", None), ("0.21.0-beta01", "0.21.0-beta01"),
    ("v10.3.0", "10.3.0"), (">=5.0.0", "5.0.0"), ("https://github.com/x/y.git", None), (None, None),
])
def test_norm_version(raw, want):
    assert check.norm_version(raw) == want


def test_gradle_string_sunset(findings):
    f = pick(findings, "android-groovy/app/build.gradle", 3)
    assert f["package"] == "maven:com.google.android.gms:play-services-ads"
    assert f["state"] == "sunset" and f["level"] == "error"
    assert "2026-06-30" in f["why"]


def test_gradle_variable_from_root_ext(findings):
    f = pick(findings, "android-groovy/app/build.gradle", 4)
    assert f["version"] == "8.1.0.0"
    assert f["sdk"].startswith("ironSource")
    assert f["state"] == "soon" and f["days"] == 31
    assert "android-groovy/build.gradle:3" in f["why"]


def test_gradle_map_notation_unpinned(findings):
    f = pick(findings, "android-groovy/app/build.gradle", 5)
    assert f["package"].endswith("play-services-ads-lite")
    assert f["state"] == "unpinned" and f["level"] == "notice"


def test_buildsrc_constant_points_at_literal(findings):
    f = pick(findings, "android-buildsrc/app/build.gradle.kts", 2)
    assert f["version"] == "23.6.0" and f["state"] == "deprecated"
    assert f["via"] == "android-buildsrc/buildSrc/src/main/kotlin/Versions.kt:2"


def test_buildsrc_constants_are_scoped():
    variables = check.gradle_vars([
        ("gradle.properties", "ads=19.0.0"),
        ("buildSrc/src/main/kotlin/Pins.kt", '''
object Versions {
    const val ads: String = "23.6.0"
    const val computed = "24." + "0.0"
    const val template = "24.${patch}"
    // const val commented = "25.0.0"
}
object Other { const val ads = "24.0.0" }
'''),
    ])
    pins = ["${Versions.ads}", "${Other.ads}", "${Missing.ads}", "${Versions.computed}",
            "${Versions.commented}", "${Versions.template}", "${rootProject.ext.ads}"]
    script = "\n".join(f'implementation("group:name:{pin}")' for pin in pins)
    found = check.parse_gradle("app/build.gradle.kts", script, variables)
    assert [f["version"] for f in found] == ["23.6.0", "24.0.0", None, None, None, None, "19.0.0"]


def test_buildsrc_does_not_guess_between_imports_or_projects():
    pin = 'object Versions { const val ads = "23.6.0" }'
    script = 'implementation("group:name:${Versions.ads}")'
    variables = check.gradle_vars([
        ("one/buildSrc/src/main/kotlin/a/Versions.kt", "package a\n" + pin),
        ("one/buildSrc/src/main/kotlin/b/Versions.kt", "package b\n" + pin),
        ("two/buildSrc/src/main/kotlin/Versions.kt", pin),
    ])
    for folder in ("one", "three"):
        (found,) = check.parse_gradle(f"{folder}/build.gradle.kts", script, variables)
        assert found["version"] is None and found["via"] is None


def test_non_ads_dependencies_ignored(findings):
    assert not [f for f in findings if "appcompat" in f["package"] or "ugui" in f["package"]]


def test_version_catalog_ref_points_at_versions_line(findings):
    f = pick(findings, "android-catalog/gradle/libs.versions.toml", 3)
    assert f["version"] == "23.6.0"
    assert f["state"] == "deprecated" and f["level"] == "notice"
    assert "libs.versions.toml:6" in f["why"]


def test_version_catalog_inline_string(findings):
    f = pick(findings, "android-catalog/gradle/libs.versions.toml", 7)
    assert f["package"] == "maven:com.applovin.mediation:ironsource-adapter"
    assert f["level"] == "warning"


def test_catalog_bundle_does_not_duplicate_library_pins():
    text = (SAMPLES / "android-catalog/gradle/libs.versions.toml").read_text("utf-8")
    text += '\n[bundles]\nads = ["play-services-ads", "applovin-ironsource"]\n'
    found = check.parse_version_catalog("gradle/libs.versions.toml", text)
    assert [(f["version"], f["line"]) for f in found] == [("23.6.0", 3), ("8.4.0.0.1", 7)]


def test_kts_next_gen_beta_and_very_old_version(findings):
    ng = pick(findings, "android-kts/app/build.gradle.kts", 2)
    assert ng["sdk"] == "GMA Next-Gen SDK (Android)" and ng["level"] == "ok"
    old = pick(findings, "android-kts/app/build.gradle.kts", 3)
    assert old["state"] == "sunset" and "2023-06-30" in old["why"]


def test_podfile_lock_wins_over_podfile(findings):
    assert not [f for f in findings if f["file"] == "ios-pods/Podfile"]
    f = pick(findings, "ios-pods/Podfile.lock", 2)
    assert f["version"] == "10.14.0" and f["state"] == "sunset"
    adapter = pick(findings, "ios-pods/Podfile.lock", 4)
    assert adapter["package"] == "pod:GoogleMobileAdsMediationIronSource"
    # Nested requirement lines of the lock are not pins.
    assert len([f for f in findings if f["file"] == "ios-pods/Podfile.lock"]) == 2


def test_podfile_without_lock_and_version(findings):
    f = pick(findings, "ios-podfile-only/Podfile", 2)
    assert f["state"] == "unpinned" and f["raw"] == "(no version)"


def test_package_resolved(findings):
    rel = "ios-spm/App.xcworkspace/xcshareddata/swiftpm/Package.resolved"
    f = pick(findings, rel, 9)
    assert f["package"] == "spm:swift-package-manager-google-mobile-ads"
    assert f["state"] == "soon" and f["days"] == 122 and "quarter" in f["why"]


def test_package_resolved_v1():
    text = json.dumps({"object": {"pins": [{"package": "GoogleMobileAds",
        "repositoryURL": "https://github.com/googleads/swift-package-manager-google-mobile-ads",
        "state": {"version": "9.14.0"}}]}, "version": 1}, indent=2)
    (f,) = check.parse_package_resolved("Package.resolved", text)
    assert f["package"] == "spm:swift-package-manager-google-mobile-ads" and f["version"] == "9.14.0"
    assert text.splitlines()[f["line"] - 1].strip() == '"version": "9.14.0"'


def test_pubspec_lock_wins_over_yaml(findings):
    assert not [f for f in findings if f["file"] == "flutter/pubspec.yaml"]
    f = pick(findings, "flutter/pubspec.lock", 14)
    assert f["version"] == "5.3.1" and f["level"] == "warning"


def test_pubspec_yaml_without_lock(findings):
    ok = pick(findings, "flutter-nolock/pubspec.yaml", 3)
    assert ok["version"] == "6.0.0" and ok["level"] == "ok"
    iron = pick(findings, "flutter-nolock/pubspec.yaml", 4)
    assert iron["package"] == "pub:gma_mediation_ironsource" and iron["level"] == "warning"


def test_unity_manifest_and_edm_xml(findings):
    f = pick(findings, "unity/Packages/manifest.json", 3)
    assert f["sdk"] == "Google Mobile Ads Unity Plugin" and f["level"] == "warning"
    xml = "unity/Assets/GoogleMobileAds/Editor/GoogleMobileAdsDependencies.xml"
    a = pick(findings, xml, 4)
    i = pick(findings, xml, 9)
    assert a["package"] == "maven:com.google.android.gms:play-services-ads" and a["version"] == "23.6.0"
    assert i["package"] == "pod:Google-Mobile-Ads-SDK" and i["version"] == "11.13.0"


def test_fail_days_and_warn_days(rows):
    packages = {p for r in rows for p in r.get("packages") or []}
    found = check.scan(SAMPLES, packages)
    never = check.assess([dict(f) for f in found], rows, TODAY, fail_days=-1)
    assert not [f for f in never if f["level"] == "error"]
    strict = check.assess([dict(f) for f in found], rows, TODAY, fail_days=200)
    assert pick(strict, "flutter/pubspec.lock", 14)["level"] == "error"
    narrow = check.assess([dict(f) for f in found], rows, TODAY, warn_days=30)
    assert pick(narrow, "flutter/pubspec.lock", 14)["level"] == "notice"  # deprecated already


def test_unknown_newer_version(rows):
    f = {"package": "pod:Google-Mobile-Ads-SDK", "raw": "99.0.0", "version": "99.0.0",
         "file": "Podfile.lock", "line": 1, "via": None}
    (out,) = check.assess([f], rows, TODAY)
    assert out["state"] == "unknown" and out["level"] == "notice"


def test_exclude(rows):
    packages = {p for r in rows for p in r.get("packages") or []}
    found = check.scan(SAMPLES, packages, exclude=["unity", "flutter"])
    assert not [f for f in found if f["file"].startswith(("unity/", "flutter/"))]
    assert [f for f in found if f["file"].startswith("flutter-nolock/")]


def test_annotations_escape_properties(findings):
    lines = check.annotations(findings)
    assert len(lines) == len([f for f in findings if f["level"] != "ok"])
    assert all(l.startswith(("::error ", "::warning ", "::notice ")) for l in lines)
    for l in lines:
        props = l.split("::")[1]
        assert props.count(",") == 2  # file=..,line=..,title=..


def test_main_exit_code_and_outputs(tmp_path, monkeypatch, capsys):
    out = tmp_path / "out"
    summ = tmp_path / "summary"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summ))
    code = check.main([str(SAMPLES), "--today", "2026-11-30"])
    assert code == 1
    vals = dict(l.split("=") for l in out.read_text().split())
    assert int(vals["found"]) >= 15 and int(vals["errors"]) == 3
    assert "Ads SDK sunsets" in summ.read_text("utf-8")
    assert check.main([str(SAMPLES), "--today", "2026-11-30", "--fail-days", "-1"]) == 0


def test_empty_repo(tmp_path, capsys):
    assert check.main([str(tmp_path), "--today", "2026-11-30"]) == 0
    assert "No mobile ads SDK found." in capsys.readouterr().out


def test_ima_past_deprecation_warns_but_never_fails(rows):
    gradle = (SAMPLES / "video-android" / "app" / "build.gradle").read_text()
    fs = check.parse_gradle("video-android/app/build.gradle", gradle, {})
    out = check.assess(fs, rows, TODAY, fail_days=0)
    old = [f for f in out if f["version"] == "3.36.0"][0]
    assert old["state"] == "sunset" and old["level"] == "warning"
    assert "no longer guaranteed" in old["why"]
    new = [f for f in out if f["version"] == "3.39.0"][0]
    assert new["level"] == "ok"


def test_ima_ios_pod_soon(findings):
    f = [f for f in findings if f["package"] == "pod:GoogleAds-IMA-iOS-SDK" and f["file"].endswith("Podfile.lock")][0]
    assert f["version"] == "3.28.4" and f["state"] == "soon" and f["level"] == "warning"


def test_ima_unrelated_media3_ignored(findings):
    assert not [f for f in findings if "media3" in f["package"]]
