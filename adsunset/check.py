"""ads-sunset-check: find mobile ads SDK versions in a project and warn before they stop serving ads.

    python3 adsunset/check.py [path] [--data sdks.json] [--warn-days 180] [--fail-days 0]

Reads the files where the version is actually pinned:

- Android: build.gradle, build.gradle.kts, gradle.properties, gradle/libs.versions.toml, buildSrc Kotlin constants
- iOS: Podfile.lock (or Podfile when there is no lock), Package.resolved
- Flutter: pubspec.lock (or pubspec.yaml when there is no lock)
- Unity: Packages/manifest.json and the *Dependencies.xml files of the
  External Dependency Manager, which pin the native Android and iOS SDKs

Each finding is printed as a GitHub annotation (::error / ::warning / ::notice)
and summarised in $GITHUB_STEP_SUMMARY when it exists. Exit code 1 when any
SDK is sunset or within --fail-days of its sunset (--fail-days -1 never fails).
"""
import argparse
import json
import os
import re
import sys
from datetime import date
from pathlib import Path

# Run by path from the action, so make the package importable without relying
# on the working directory (which is the scanned repo).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from adsunset.version import in_range, split  # noqa: E402

SKIP_DIRS = {".git", "node_modules", "build", ".gradle", ".dart_tool", "Pods", "Library",
             "Temp", "Logs", "obj", ".venv", "venv", "__pycache__", ".idea", "DerivedData"}
MAX_BYTES = 2_000_000


def norm_version(raw):
    """'^5.1.0' -> '5.1.0', '~> 11.2' -> '11.2', '[23.0.0]' -> '23.0.0', '23.+' -> '23'.
    Returns None when nothing usable is pinned ('+', 'latest.release', a git URL)."""
    if raw is None:
        return None
    v = raw.strip().strip("'\"")
    m = re.match(r"^[\[(]\s*([^,\])]+)", v)  # Maven range: keep the lower bound
    if m:
        v = m[1]
    v = re.sub(r"^(?:\^|~>|~|>=|<=|==|=|>|<)\s*", "", v).strip()
    v = v.lstrip("v")
    v = re.sub(r"\.?\+$", "", v) if not re.search(r"\d\+\d", v) else v
    if not re.match(r"^\d+(\.\d+)*([-+][\w.\-+]*)?$", v):
        return None
    return v


def _line_of(text, pos):
    return text.count("\n", 0, pos) + 1


# ---------------------------------------------------------------- Android

GRADLE_STR = re.compile(r"""['"]([\w.\-]+):([\w.\-]+):([^'"@\s]+?)(?:@\w+)?['"]""")
GRADLE_MAP = re.compile(
    r"""group\s*[:=]\s*['"]([\w.\-]+)['"]\s*,\s*name\s*[:=]\s*['"]([\w.\-]+)['"]\s*,\s*version\s*[:=]\s*['"]([^'"]+)['"]""")
GRADLE_VAR = re.compile(r"""^\s*(?:ext\.|def\s+|val\s+|var\s+|const\s+val\s+)?(\w+)\s*=\s*['"]([\w.\-+\[\]()]+)['"]""", re.M)
GRADLE_EXT_MAP = re.compile(r"""^\s*(\w+)\s*[:=]\s*['"](\d[\w.\-+]*)['"]\s*,?\s*$""", re.M)
PROP = re.compile(r"^\s*([\w.\-]+)\s*[=:]\s*(\S+)\s*$", re.M)
BUILDSRC = re.compile(r"(?:^|/)buildSrc/src/main/kotlin/.+\.kt$")
KOTLIN_OBJECT = re.compile(r"^[ \t]*(?:public\s+)?object\s+(\w+)\s*\{([^{}]*)\}", re.M)
KOTLIN_CONST = re.compile(
    r'^[ \t]*(?:public\s+)?const\s+val\s+(\w+)\s*(?::\s*String\s*)?=\s*"([\w.\-+]+)"[ \t]*;?[ \t]*$', re.M)


def _buildsrc_constants(text):
    """Only flat objects and string literals. Keep line numbers when skipping comments and raw strings."""
    text = re.sub(r'//[^\n]*|/\*.*?\*/|""".*?"""|\$\{[^{}\n]*\}',
                  lambda m: " " + "\n" * m[0].count("\n"), text, flags=re.S)
    for obj in KOTLIN_OBJECT.finditer(text):
        for pin in KOTLIN_CONST.finditer(obj[2]):
            yield f"{obj[1]}.{pin[1]}", pin[2], _line_of(text, obj.start(2) + pin.start(2))


def gradle_vars(files):
    """Variables that might hold a version: ext.x = '1', val x = "1", x=1 in gradle.properties."""
    out = {}
    for rel, text in files:
        name = rel.rsplit("/", 1)[-1]
        if name == "gradle.properties":
            for m in PROP.finditer(text):
                out.setdefault(m[1], (m[2], rel, _line_of(text, m.start(2))))
        elif name.endswith((".gradle", ".gradle.kts")):
            for rx in (GRADLE_VAR, GRADLE_EXT_MAP):
                for m in rx.finditer(text):
                    out.setdefault(m[1], (m[2], rel, _line_of(text, m.start(2))))
        elif name.endswith(".kt"):
            source = BUILDSRC.search(rel)
            if source:
                root = Path(rel[:source.start()])
                for key, value, line in _buildsrc_constants(text):
                    # Two packages can declare the same object name. Don't guess the import.
                    out[root, key] = None if (root, key) in out else (value, rel, line)
    return out


def _resolve(v, variables, rel):
    """'$x', '${x}', '${rootProject.ext.x}', '${libs.versions.x.get()}' -> value via variables."""
    m = re.fullmatch(r"\$\{?([\w.]+?)(?:\.get\(\))?\}?", v)
    if not m:
        return v, None
    name = m[1]
    if "." in name and name[0].isupper():
        # A missing Versions.ads must not pick up an unrelated ext.ads.
        if v != "${" + name + "}":
            return None, None
        hit = next((variables[root, name] for root in Path(rel).parents if (root, name) in variables), None)
    else:
        hit = variables.get(name.split(".")[-1])
    return (hit[0], hit) if hit else (None, None)


def parse_gradle(rel, text, variables):
    out = []
    for rx in (GRADLE_STR, GRADLE_MAP):
        for m in rx.finditer(text):
            g, a, v = m[1], m[2], m[3]
            line = _line_of(text, m.start())
            raw, via = _resolve(v, variables, rel)
            out.append({"package": f"maven:{g}:{a}", "raw": v if raw is None else raw,
                        "version": norm_version(raw), "file": rel, "line": line,
                        "via": f"{via[1]}:{via[2]}" if via else None})
    return out


def parse_version_catalog(rel, text):
    """gradle/libs.versions.toml: [versions] + [libraries] with version.ref."""
    versions, out, section = {}, [], None
    for i, line in enumerate(text.splitlines(), 1):
        s = line.split("#", 1)[0].strip()
        sec = re.match(r"^\[(\w+)\]$", s)
        if sec:
            section = sec[1]
            continue
        if section == "versions":
            m = re.match(r"""^([\w.\-]+)\s*=\s*(?:['"]([^'"]+)['"]|\{.*?(?:strictly|require|prefer)\s*=\s*['"]([^'"]+)['"].*\})""", s)
            if m:
                versions[m[1]] = (m[2] or m[3], i)
        elif section == "libraries":
            m = re.match(r"""^[\w.\-]+\s*=\s*['"]([\w.\-]+):([\w.\-]+):([^'"]+)['"]""", s)
            if m:
                out.append((m[1], m[2], m[3], None, i))
                continue
            if "{" not in s:
                continue
            mod = re.search(r"""module\s*=\s*['"]([\w.\-]+):([\w.\-]+)['"]""", s)
            grp = re.search(r"""group\s*=\s*['"]([\w.\-]+)['"]""", s)
            nam = re.search(r"""\bname\s*=\s*['"]([\w.\-]+)['"]""", s)
            ref = re.search(r"""version(?:\.ref\s*=\s*|\s*=\s*\{\s*ref\s*=\s*)['"]([\w.\-]+)['"]""", s)
            ver = re.search(r"""version\s*=\s*['"]([^'"]+)['"]""", s)
            if mod:
                g, a = mod[1], mod[2]
            elif grp and nam:
                g, a = grp[1], nam[1]
            else:
                continue
            out.append((g, a, ver[1] if ver else None, ref[1] if ref else None, i))
    found = []
    for g, a, v, ref, i in out:
        line, via = i, None
        if ref:
            hit = versions.get(ref)
            v = hit[0] if hit else None
            if hit:
                line, via = hit[1], f"{rel}:{i}"
        found.append({"package": f"maven:{g}:{a}", "raw": v, "version": norm_version(v),
                      "file": rel, "line": line, "via": via})
    return found


# ---------------------------------------------------------------- iOS

def parse_podfile_lock(rel, text):
    out, in_pods = [], False
    for i, line in enumerate(text.splitlines(), 1):
        if re.match(r"^\S", line):
            in_pods = line.startswith("PODS:")
            continue
        if not in_pods:
            continue
        m = re.match(r"^  - ([^\s(]+) \(([^)]+)\)", line)
        if m:
            name = m[1].split("/")[0]
            out.append({"package": f"pod:{name}", "raw": m[2], "version": norm_version(m[2]),
                        "file": rel, "line": i, "via": None})
    return out


POD_LINE = re.compile(r"""^\s*pod\s+['"]([^'"/]+)(?:/[^'"]*)?['"]\s*(?:,\s*['"]([^'"]+)['"])?""", re.M)


def parse_podfile(rel, text):
    return [{"package": f"pod:{m[1]}", "raw": m[2], "version": norm_version(m[2]),
             "file": rel, "line": _line_of(text, m.start()), "via": None}
            for m in POD_LINE.finditer(text)]


def _spm_identity(url):
    return url.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git").lower()


def parse_package_resolved(rel, text):
    try:
        data = json.loads(text)
    except ValueError:
        return []
    pins = data.get("pins") or (data.get("object") or {}).get("pins") or []
    out = []
    for p in pins:
        url = p.get("location") or p.get("repositoryURL") or ""
        ident = (p.get("identity") or _spm_identity(url)).lower()
        v = (p.get("state") or {}).get("version")
        # Line of the pin: first occurrence of its URL, then its "version".
        line = 1
        pos = text.find(url) if url else -1
        if pos >= 0:
            vpos = text.find('"version"', pos)
            line = _line_of(text, vpos if vpos >= 0 else pos)
        out.append({"package": f"spm:{ident}", "raw": v, "version": norm_version(v),
                    "file": rel, "line": line, "via": None})
    return out


# ---------------------------------------------------------------- Flutter

def parse_pubspec_lock(rel, text):
    out, current, cur_line = [], None, 0
    for i, line in enumerate(text.splitlines(), 1):
        m = re.match(r"^  ([\w]+):\s*$", line)
        if m:
            current, cur_line = m[1], i
            continue
        m = re.match(r"""^    version:\s*['"]?([^'"\s]+)['"]?""", line)
        if m and current:
            out.append({"package": f"pub:{current}", "raw": m[1], "version": norm_version(m[1]),
                        "file": rel, "line": i, "via": None})
            current = None
    return out


def parse_pubspec_yaml(rel, text):
    out, section = [], None
    for i, line in enumerate(text.splitlines(), 1):
        top = re.match(r"^(\w+):", line)
        if top:
            section = top[1]
            continue
        if section not in ("dependencies", "dev_dependencies", "dependency_overrides"):
            continue
        m = re.match(r"""^  ([\w]+):\s*['"]?([^'"\s#]+)['"]?\s*(?:#.*)?$""", line)
        if m:
            out.append({"package": f"pub:{m[1]}", "raw": m[2], "version": norm_version(m[2]),
                        "file": rel, "line": i, "via": None})
    return out


# ---------------------------------------------------------------- Unity

UPM_LINE = re.compile(r'"([\w.\-]+)"\s*:\s*"([^"]+)"')
EDM_ANDROID = re.compile(r"""<androidPackage\s+spec\s*=\s*["']([\w.\-]+):([\w.\-]+):([^"']+)["']""")
EDM_IOS = re.compile(r"""<iosPod\s+name\s*=\s*["']([^"'/]+)(?:/[^"']*)?["'][^>]*?\sversion\s*=\s*["']([^"']+)["']""")


def parse_unity_manifest(rel, text):
    try:
        deps = json.loads(text).get("dependencies") or {}
    except ValueError:
        return []
    out = []
    for m in UPM_LINE.finditer(text):
        if m[1] in deps:
            out.append({"package": f"upm:{m[1]}", "raw": m[2], "version": norm_version(m[2]),
                        "file": rel, "line": _line_of(text, m.start()), "via": None})
    return out


def parse_edm_xml(rel, text):
    out = []
    for m in EDM_ANDROID.finditer(text):
        out.append({"package": f"maven:{m[1]}:{m[2]}", "raw": m[3], "version": norm_version(m[3]),
                    "file": rel, "line": _line_of(text, m.start()), "via": None})
    for m in EDM_IOS.finditer(text):
        out.append({"package": f"pod:{m[1]}", "raw": m[2], "version": norm_version(m[2]),
                    "file": rel, "line": _line_of(text, m.start()), "via": None})
    return out


# ---------------------------------------------------------------- scan

def _wanted(name, rel):
    return (name.endswith((".gradle", ".gradle.kts")) or name == "gradle.properties"
            or (name.endswith(".kt") and BUILDSRC.search(rel) is not None)
            or name.endswith(".versions.toml") or name in ("Podfile", "Podfile.lock", "Package.resolved",
                                                           "pubspec.lock", "pubspec.yaml")
            or (name == "manifest.json" and rel.endswith("Packages/manifest.json"))
            or (name.endswith("Dependencies.xml")))


def iter_files(root, exclude=()):
    root = Path(root)
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            p = Path(dirpath) / name
            rel = p.relative_to(root).as_posix()
            if not _wanted(name, rel):
                continue
            if any(rel.startswith(x.rstrip("/") + "/") or rel == x for x in exclude):
                continue
            try:
                if p.stat().st_size > MAX_BYTES:
                    continue
                yield rel, p.read_text("utf-8")
            except (OSError, UnicodeDecodeError):
                continue


def scan(root, packages, exclude=()):
    """All pins of the packages we know about: [{package, raw, version, file, line, via}]."""
    files = list(iter_files(root, exclude))
    names = {rel for rel, _ in files}
    variables = gradle_vars(files)
    found = []
    for rel, text in files:
        name = rel.rsplit("/", 1)[-1]
        folder = rel[: -len(name)]
        if name.endswith((".gradle", ".gradle.kts")):
            found += parse_gradle(rel, text, variables)
        elif name.endswith(".versions.toml"):
            found += parse_version_catalog(rel, text)
        elif name == "Podfile.lock":
            found += parse_podfile_lock(rel, text)
        elif name == "Podfile" and folder + "Podfile.lock" not in names:
            found += parse_podfile(rel, text)
        elif name == "Package.resolved":
            found += parse_package_resolved(rel, text)
        elif name == "pubspec.lock":
            found += parse_pubspec_lock(rel, text)
        elif name == "pubspec.yaml" and folder + "pubspec.lock" not in names:
            found += parse_pubspec_yaml(rel, text)
        elif name == "manifest.json":
            found += parse_unity_manifest(rel, text)
        elif name.endswith("Dependencies.xml"):
            found += parse_edm_xml(rel, text)
    seen, out = set(), []
    for f in found:
        if f["raw"] is None:
            f["raw"] = "(no version)"
        if f["package"] not in packages:
            continue
        k = (f["package"], f["version"], f["file"], f["line"])
        if k not in seen:
            seen.add(k)
            out.append(f)
    return out


# ---------------------------------------------------------------- assess

def _tuple(v):
    parts, _ = split(v)
    return tuple(int(p) if p.isdigit() else 0 for p in parts) or (0,)


def _match(rows, version):
    """Row covering `version`, or ('older', row) when it predates every row."""
    hit = [r for r in rows if in_range(version, r["min"], r["max"])]
    if hit:
        return hit[0], False
    tag = split(version)[1]
    same = [r for r in rows if split(r["min"])[1] == tag and r["min"] not in ("0", "")]
    if same:
        oldest = min(same, key=lambda r: _tuple(r["min"]))
        if _tuple(version) < _tuple(oldest["min"]):
            return oldest, True
    return None, False


def _when(days):
    if days == 0:
        return "today"
    if days < 0:
        return f"{-days} day" + ("" if days == -1 else "s") + " ago"
    return f"in {days} day" + ("" if days == 1 else "s")


def assess(findings, rows, today, warn_days=180, fail_days=0):
    by_pkg = {}
    for r in rows:
        for p in r.get("packages") or []:
            by_pkg.setdefault(p, []).append(r)
    for f in findings:
        cand = by_pkg.get(f["package"], [])
        f["sdk"] = cand[0]["sdk"] if cand else f["package"]
        f["days"], f["entry"] = None, None
        if f["version"] is None:
            f["state"], f["why"] = "unpinned", "no version pinned, cannot check it" if f["raw"] == "(no version)" else f"version '{f['raw']}' is not pinned, cannot check it"
        else:
            row, older = _match(cand, f["version"])
            f["entry"] = row
            if row is None:
                f["state"], f["why"] = "unknown", "version not in the official timetable"
            elif older:
                f["state"] = "sunset"
                f["why"] = f"older than {row['label']}, the oldest range on the official page, which is already sunset" \
                    if row["status"] == "sunset" else f"older than {row['label']}, the oldest range on the official page"
            else:
                days = (date.fromisoformat(row["sunset"]) - today).days if row.get("sunset") else None
                f["days"] = days
                q = " (announced as a quarter, counted from its first day)" \
                    if row.get("sunset_precision") == "quarter" else ""
                if days is None:
                    f["state"], f["why"] = "ok", "no sunset date announced"
                elif days < 0 and row.get("soft"):
                    f["state"], f["why"] = "sunset", f"deprecated on {row['sunset']}: ad serving is no longer guaranteed{q}"
                elif days < 0:
                    f["state"], f["why"] = "sunset", f"stopped serving ads on {row['sunset']}{q}"
                elif days <= warn_days and row.get("soft"):
                    f["state"], f["why"] = "soon", \
                        f"deprecated {row['sunset']}, {_when(days)}; ad serving is not guaranteed after that"
                elif days <= warn_days:
                    f["state"], f["why"] = "soon", f"sunset {row['sunset']}, {_when(days)}{q}"
                elif row.get("deprecated") and row["deprecated"] <= today.isoformat():
                    f["state"], f["why"] = "deprecated", \
                        f"deprecated since {row['deprecated']}, sunset {row['sunset']}{q}"
                elif row.get("soft"):
                    f["state"], f["why"] = "ok", f"supported until {row['sunset']}"
                else:
                    f["state"], f["why"] = "ok", f"supported, sunset {row['sunset']}{q}"
        soft = f["entry"] is not None and f["entry"].get("soft")
        failing = not soft and fail_days >= 0 and (f["state"] == "sunset"
                                                   or (f["days"] is not None and f["days"] <= fail_days))
        if failing:
            f["level"] = "error"
        elif f["state"] in ("sunset", "soon"):
            f["level"] = "warning"
        elif f["state"] in ("deprecated", "unknown", "unpinned"):
            f["level"] = "notice"
        else:
            f["level"] = "ok"
        if f["entry"] is not None and f["state"] in ("sunset", "soon", "deprecated"):
            f["why"] += f". Source: {f['entry']['source']}"
        if f.get("via"):
            f["why"] += f" (used at {f['via']})"
    return findings


def _ann(s):
    return s.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def _prop(s):
    return _ann(s).replace(":", "%3A").replace(",", "%2C")


def annotations(findings):
    out = []
    for f in findings:
        if f["level"] == "ok":
            continue
        title = f"{f['sdk']} {f['raw']}"
        out.append(f"::{f['level']} file={_prop(f['file'])},line={f['line']},title={_prop(title)}::"
                   f"{_ann(title + ': ' + f['why'])}")
    return out


ORDER = {"error": 0, "warning": 1, "notice": 2, "ok": 3}
ICON = {"error": "🔴", "warning": "🟠", "notice": "⚪", "ok": "🟢"}


def summary(findings, today):
    lines = [f"## Ads SDK sunsets ({today.isoformat()})", ""]
    if not findings:
        lines.append("No mobile ads SDK found.")
        return "\n".join(lines) + "\n"
    rows = sorted(findings, key=lambda f: (ORDER[f["level"]], f["days"] if f["days"] is not None else 10**6))
    lines += ["| | SDK | Version | Where | Status |", "|---|---|---|---|---|"]
    for f in rows:
        lines.append(f"| {ICON[f['level']]} | {f['sdk']} | `{f['raw']}` | `{f['file']}:{f['line']}` "
                     f"| {f['why'].split('. Source:')[0]} |")
    lines += ["", "Dates: [ads-sdk-sunset](https://jesusborobia3.github.io/ads-sdk-sunset/)."]
    return "\n".join(lines) + "\n"


def main(argv=None):
    here = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(prog="ads-sunset-check")
    ap.add_argument("path", nargs="?", default=".")
    ap.add_argument("--data", default=str(here / "data" / "sdks.json"))
    ap.add_argument("--warn-days", type=int, default=180)
    ap.add_argument("--fail-days", type=int, default=0,
                    help="fail if an SDK is sunset or within N days of it; -1 never fails")
    ap.add_argument("--exclude", default="", help="comma-separated paths to skip")
    ap.add_argument("--today", default=None, help=argparse.SUPPRESS)
    ap.add_argument("--json", action="store_true", help="print findings as JSON instead")
    a = ap.parse_args(argv)
    today = date.fromisoformat(a.today) if a.today else date.today()
    rows = json.loads(Path(a.data).read_text("utf-8"))
    packages = {p for r in rows for p in r.get("packages") or []}
    exclude = [x.strip() for x in a.exclude.split(",") if x.strip()]
    findings = assess(scan(a.path, packages, exclude), rows, today, a.warn_days, a.fail_days)
    base = os.path.relpath(a.path)
    if base != ".":
        for f in findings:
            f["file"] = Path(os.path.normpath(os.path.join(base, f["file"]))).as_posix()
    if a.json:
        print(json.dumps([{k: v for k, v in f.items() if k != "entry"} for f in findings], indent=1))
    else:
        for line in annotations(findings):
            print(line)
        print(summary(findings, today))
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(summary(findings, today))
    if os.environ.get("GITHUB_OUTPUT"):
        n = {lv: sum(1 for f in findings if f["level"] == lv) for lv in ("error", "warning", "notice")}
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
            fh.write(f"found={len(findings)}\nerrors={n['error']}\nwarnings={n['warning']}\n")
    return 1 if any(f["level"] == "error" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
