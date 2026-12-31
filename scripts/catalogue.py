"""Shared by every script here and by the MkDocs build: where things are, and how versions are compared."""
import functools, io, json, os, re, shutil, subprocess, tarfile, urllib.error, urllib.request, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("CATALOGUE_DATA", ROOT / "data"))  # another folder to try the site with made-up results
DESIGNS = ROOT / "designs"
RESULTS = DATA / "results"
PICTURES = ROOT / "docs" / "img" / "designs"
PER_FOLDER = 500
# Two passing versions whose area or volume differ by more than this share are flagged.
CHANGE = 1e-5

PASS = "pass"
STATUS = {
    "pass": "Pass",
    "fail": "Fail",
    "wrong": "Fail: wrong shape",
    "timeout": "Fail: never finishes",
    "memory": "Fail: out of memory",
    "crash": "Fail: crash",
}


def read(path, default=None):
    path = Path(path)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def write(path, value):
    """One entry per line, so a change to one design is a one-line diff."""
    path = Path(path)
    line = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    many = next((k for k in ("designs", "issues") if isinstance(value, dict) and k in value), None)
    if many:
        head = {k: v for k, v in value.items() if k != many}
        rows = value[many]
        body = ",\n".join(f"{line(k)}:{line(rows[k])}" for k in sorted(rows))
        text = "{" + "".join(f"{line(k)}:{line(v)},\n" for k, v in head.items()) + line(many) + ":{\n" + body + "\n}}\n"
    else:
        text = json.dumps(value, ensure_ascii=False, indent=1) + "\n"
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def designs():
    return read(DATA / "designs.json", {"designs": {}})["designs"]


def versions():
    """Every tested version, oldest first."""
    found = [read(p) for p in sorted(RESULTS.glob("*.json"))]
    return sorted(found, key=lambda v: (v["version"].get("scx_date") or v["version"]["collected"], v["version"]["collected"]))


def name(version):
    """scx 0.5.0 for a release, scx ca3a8dc3ce for a build from source"""
    return "scx " + version["id"]


def program():
    """The installed command-line SolidCraft that has scx."""
    return shutil.which("solidcraft-scx-cli") or shutil.which("solidcraft-cli")


def differs(a, b):
    return a is not None and b is not None and abs(a - b) > CHANGE * max(abs(a), abs(b), 1e-9)


def history(design, tested):
    """One row per tested version, oldest first. A change of area or volume is flagged only between two
    versions that both pass: when a design starts or stops building, its shape is expected to change."""
    rows, last = [], None
    for v in tested:
        r = v["designs"].get(design)
        if r is None:
            continue
        row = dict(r, version=v["version"], ok=r["status"] == PASS, area_change=None, volume_change=None, against=None)
        if row["ok"]:
            if last:
                for k in ("area", "volume"):
                    if differs(r.get(k), last.get(k)):
                        row[k + "_change"] = r[k] - last[k]
                        row["against"] = last["version"]
            last = row
        row["flag"] = row["area_change"] is not None or row["volume_change"] is not None
        before = rows[-1] if rows else None
        row["turned"] = "" if not before or before["ok"] == row["ok"] else ("fixed" if row["ok"] else "broken")
        rows.append(row)
    return rows


def document(path):
    with zipfile.ZipFile(path) as z:
        return json.loads(z.read("document.json"))


def write_design(path, doc):
    """A .sc with the design only: no saved result, so every program that opens it has to build it."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, text in (("container.json", '{"format":"solidcraft-container/1"}'), ("document.json", json.dumps(doc, ensure_ascii=False, separators=(",", ":")))):
            i = zipfile.ZipInfo(n, (1980, 1, 1, 0, 0, 0))
            i.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(i, text)


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


# A time counts as changed when it moved by more than this share and this many milliseconds: less is noise.
FASTER, NOISE_MS = 0.10, 5


def highlights(tested):
    """What moved from each version to the next: [one summary per version, oldest first]."""
    out, before, last = [], None, {}  # last: the result of the last version that passed, as for the flag on a design
    for v in tested:
        D, about = v["designs"], v["version"]
        ok = {i for i, r in D.items() if r["status"] == PASS}
        h = dict(version=about, name=name(about), n=len(D), ok=len(ok), refused=sum(r["status"] == "fail" for r in D.values()),
                 endless=sum(r["status"] == "timeout" for r in D.values()), other=sum(r["status"] in ("wrong", "crash", "memory") for r in D.values()),
                 total=sum(D[i]["ms"] for i in ok), typical=median([D[i]["ms"] for i in ok]), before=None, speed=None)
        if before:
            B = before["designs"]
            both = set(B) & set(D)
            was = {i for i in both if B[i]["status"] == PASS}
            h.update(before=before["version"], before_name=name(before["version"]), fixed=sorted((ok & both) - was), broken=sorted(was - ok),
                     added=len(set(D) - set(B)), changed=sorted(i for i in ok if i in last and any(differs(D[i].get(k), last[i].get(k)) for k in ("area", "volume"))))
            faster, slower = {}, {}
            for i in ok & was:
                by = D[i]["ms"] - B[i]["ms"]
                if abs(by) > max(NOISE_MS, FASTER * B[i]["ms"]):
                    (slower if by > 0 else faster)[i] = abs(by)
            rank = lambda d: sorted(d, key=lambda i: -d[i])
            h["speed"] = dict(faster=faster, slower=slower, saved=sum(faster.values()), lost=sum(slower.values()), same=len(ok & was) - len(faster) - len(slower),
                              ratio=median([D[i]["ms"] / B[i]["ms"] for i in ok & was if B[i]["ms"] >= NOISE_MS]),
                              top_faster=[(i, B[i]["ms"], D[i]["ms"]) for i in rank(faster)[:5]], top_slower=[(i, B[i]["ms"], D[i]["ms"]) for i in rank(slower)[:5]])
        out.append(h)
        before = v
        last.update((i, D[i]) for i in ok)
    return out


def same_work(tested):
    """The time of the designs that pass in every version, so that the work is the same: (how many, [milliseconds])"""
    ids = set.intersection(*({i for i, r in v["designs"].items() if r["status"] == PASS} for v in tested)) if tested else ()
    return len(ids), [sum(v["designs"][i]["ms"] for i in ids) for v in tested]


def median(x):
    x = sorted(x)
    return (x[(len(x) - 1) // 2] + x[len(x) // 2]) / 2 if x else None


RAM_MB = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // 2**20
MEMORY_MB = max(1200, RAM_MB // 6)  # one build may use this much


@functools.cache
def can_cap():
    """Whether systemd-run is there and works, which under WSL it may not."""
    return bool(shutil.which("systemd-run")) and subprocess.run(["systemd-run", "--user", "--scope", "-q", "true"], capture_output=True).returncode == 0


def capped(cmd):
    if can_cap():
        return ["systemd-run", "--user", "--scope", "-q", "-p", f"MemoryMax={MEMORY_MB}M", "-p", "MemorySwapMax=0", *cmd]
    return cmd


def release_commit(version):
    """The scx commit a release on crates.io was made from, which the crate itself records: not every release has a tag."""
    url = f"https://static.crates.io/crates/scx-brep/scx-brep-{version}.crate"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "shape-catalogue"}), timeout=30) as r:
            crate = tarfile.open(fileobj=io.BytesIO(r.read()))
        return json.load(crate.extractfile(f"scx-brep-{version}/.cargo_vcs_info.json"))["git"]["sha1"]
    except (OSError, KeyError, tarfile.TarError):
        return None
