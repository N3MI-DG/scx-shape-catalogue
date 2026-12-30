#!/usr/bin/env python3
"""Build every design with the installed SolidCraft and its scx kernel, and record what happened.

  collect.py                 all designs not yet recorded for the installed version
  collect.py --redo          all of them again
  collect.py C0301 C0990     only these, again

Writes data/results/<scx version>.json: pass or fail, the error, time per step, area, volume. It saves as it goes,
so a stopped run carries on where it was. Nothing is drawn here: run pictures.py afterwards (or update.sh for both).

Times are the program's own for each step. A design that builds in under 3 s is built three times and the middle
time kept. Leave the computer alone while it runs.
"""
import argparse, datetime, json, os, shutil, statistics, subprocess, sys, tempfile, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from catalogue import *

LIMIT = 120  # seconds before a design counts as never finishing
SCX, APP = "tangency-labs/scx", "tangency-labs/solidcraft"


def fetch(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "shape-catalogue"}), timeout=15) as r:
            return r.read().decode()
    except Exception as e:
        print(f"note: could not read {url}: {e}", file=sys.stderr)


def version(cli, scx=None):
    """Which scx is in the program. --scx says it; else the BUILD file beside a program made by build_release.py or
    build_scx; else the Cargo.lock that this version of SolidCraft was released with."""
    beside = Path(cli).resolve().parent.parent / "BUILD"
    build = dict(l.split(" ", 1) for l in beside.read_text().splitlines() if " " in l) if beside.exists() else {}
    app = subprocess.run([cli, "--version"], capture_output=True, text=True).stdout.split()[-1]
    scx = scx or build.get("scx-release") or build.get("scx") or shipped(app)
    v = dict(id=scx, scx_release=None, scx_commit=None, scx_date=None, solidcraft=app, build=build.get("release"),
             collected=datetime.date.today().isoformat(), limit_s=LIMIT)
    if re.fullmatch(r"\d+\.\d+\.\d+\S*", scx):
        crate = fetch(f"https://crates.io/api/v1/crates/scx-brep/{scx}")
        if not crate:
            sys.exit(f"scx {scx} is not on crates.io. For a build from source, give its commit with --scx.")
        v["scx_release"], v["scx_date"] = scx, json.loads(crate)["version"]["created_at"]
        about = fetch(f"https://api.github.com/repos/{SCX}/commits/v{scx}")
        v["scx_commit"] = about and json.loads(about)["sha"]
    else:
        about = fetch(f"https://api.github.com/repos/{SCX}/commits/{scx}")
        v["scx_commit"] = json.loads(about)["sha"] if about else scx
        v["scx_date"] = about and json.loads(about)["commit"]["committer"]["date"]
        v["id"] = v["scx_commit"][:10]
    return v


def shipped(app):
    lock = fetch(f"https://raw.githubusercontent.com/{APP}/v{app}/Cargo.lock")
    m = lock and re.search(r'^name = "scx-blend"\nversion = "([^"]+)"\nsource = "([^"]+)"', lock, re.M)
    if m:
        return m[2].split("#")[1] if m[2].startswith("git+") else m[1]
    sys.exit(f"SolidCraft {app} does not include the scx kernel, as far as its Cargo.lock says. If it does, name the version with --scx."
             if lock else f"Could not find out which scx is in SolidCraft {app}: name it with --scx.")


def build(cli, file, home, limit=LIMIT):
    """One build from nothing: (report, None) or (None, (status, what happened, seconds)).
    The program keeps a built copy of each file it opens in its data folder and reads it the next time, which
    takes no time at all. So every build gets an empty data folder of its own."""
    with tempfile.TemporaryDirectory(dir=home) as own:
        return build_in(cli, file, own, limit)


def build_in(cli, file, own, limit):
    env = dict(os.environ, XDG_DATA_HOME=own, XDG_CACHE_HOME=own)
    out = os.path.join(own, "report.json")
    t = time.time()
    p = subprocess.Popen(capped([cli, "eval", str(file), "--json-out", out, "--quiet"]), env=env, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    try:
        err = p.communicate(timeout=limit)[1]
    except subprocess.TimeoutExpired:
        p.kill()
        p.communicate()
        return None, ("timeout", f"Stopped after {limit} s without a result", limit)
    try:
        j = json.loads(Path(out).read_text(encoding="utf-8"))
    except Exception:
        s = round(time.time() - t, 2)
        if re.search(r"os error (28|122)\b|No space left|quota exceeded", err):  # says nothing about the design
            raise RuntimeError(f"No room left in {tempfile.gettempdir()}: free some, or set TMPDIR to another folder")
        if p.returncode in (-9, 137):
            return None, ("memory", f"Stopped when it had used {MEMORY_MB} MB of memory", s)
        return None, ("crash", err.strip().replace(str(file), "the design").replace(own, "the data folder")[-600:] or f"Exit code {p.returncode}", s)
    if any(f["ms"] is None and not f["error"] and not f["suppressed"] for f in j["timeline"]):
        raise RuntimeError(f"{file}: the result came from a cache, so its times mean nothing")
    return j, None


def one(cli, d, home):
    j, bad = build(cli, ROOT / d["file"], home)
    if bad:
        return dict(status=bad[0], error=bad[1], ms=bad[2] * 1000, total=bad[2] * 1000)
    runs = [j]
    while len(runs) < 3 and sum(f["ms"] or 0 for f in j["timeline"]) < 3000:
        k, bad = build(cli, ROOT / d["file"], home)
        if bad:
            return dict(status=bad[0], error=bad[1] + " (it did finish on another try)", ms=bad[2] * 1000, total=bad[2] * 1000)
        runs.append(k)
    ms = {f["id"]: statistics.median(r["timeline"][n]["ms"] or 0 for r in runs) for n, f in enumerate(j["timeline"])}
    errors = [f for f in j["timeline"] if f["error"]]
    r = dict(status="pass", ms=round(sum(ms[i] for i in d["steps"]), 2), total=round(sum(ms.values()), 2),
             steps=[[f["name"], f["type"].removesuffix("Feature"), round(ms[f["id"]], 2), int(f["id"] in d["steps"])] for f in j["timeline"]],
             area=j["total"]["area_mm2"], volume=j["total"]["volume_mm3"], faces=j["total"]["faces"], bodies=j["body_count"])
    warn = [f["warning"] for f in j["timeline"] if f["warning"]]
    if warn:
        r["warning"] = "; ".join(warn)
    if errors:
        r.update(status="fail", failed=errors[0]["name"], error=errors[0]["error"], failed_id=errors[0]["id"])
    elif any(not b.get("closed") for b in j["bodies"]) or not j["bodies"]:
        r.update(status="wrong", error="It reports success, but the result is not a closed solid.")
    elif d.get("undo"):
        doc = document(ROOT / d["file"])
        doc["features"] = [f for f in doc["features"] if f["id"] < d["steps"][0]]
        with tempfile.NamedTemporaryFile(suffix=".sc", dir=home) as t:
            write_design(t.name, doc)
            before, bad = build(cli, t.name, home)
        want = before and before["total"]["volume_mm3"]
        if want and abs(r["volume"] - want) > 1e-4 * want:
            r.update(status="wrong", error=f"It reports success, but taking the fillet away does not give back the shape: the volume is {r['volume']:.2f} mm³, and it was {want:.2f} mm³ before the fillet.")
    return r


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("only", nargs="*")
    a.add_argument("--cli", default=program(), help="the program to test with")
    a.add_argument("--scx", metavar="VERSION", help="the scx in it, a release such as 0.5.0 or a commit, if it cannot be found out")
    a.add_argument("--redo", action="store_true")
    a.add_argument("--jobs", type=int, default=2, help="side by side; more makes the times less steady")
    a.add_argument("--out", type=Path, default=RESULTS)
    a = a.parse_args()
    if not a.cli:
        sys.exit("No solidcraft-cli is installed: give the program with --cli.")
    v = version(a.cli, a.scx)
    path = a.out / f"{v['id']}.json"
    done = read(path, {"version": v, "designs": {}})
    was = done["version"]
    if was["solidcraft"] != v["solidcraft"] and not (a.redo and not a.only):
        sys.exit(f"{name(v)} was tested with SolidCraft {was['solidcraft']}, and this is {v['solidcraft']}. Use --redo to replace all its results.")
    if a.redo and not a.only:
        done["designs"] = {}
    done["version"] = {**done["version"], **{k: x for k, x in v.items() if x is not None}}
    D = designs()
    todo = [i for i in (a.only or sorted(D)) if a.only or a.redo or i not in done["designs"]]
    if unknown := [i for i in todo if i not in D]:
        sys.exit("Not in the catalogue: " + ", ".join(unknown))
    print(f"{name(v)}, SolidCraft {v['solidcraft']}: {len(todo)} designs to build", flush=True)
    t0 = saved = time.time()
    with tempfile.TemporaryDirectory(prefix="shape-catalogue-") as home, ThreadPoolExecutor(a.jobs) as pool:
        jobs = {pool.submit(one, a.cli, D[i], home): i for i in todo}
        try:
            for n, f in enumerate(as_completed(jobs), 1):
                done["designs"][jobs[f]] = f.result()
                if time.time() - saved > 15:
                    write(path, done)
                    saved = time.time()
                    print(f"{n} of {len(todo)}, {saved - t0:.0f} s", flush=True)
        except (KeyboardInterrupt, RuntimeError) as e:
            pool.shutdown(cancel_futures=True)
            write(path, done)
            sys.exit(f"Stopped: {e or 'interrupted'}. What is done is kept: run it again to carry on.")
        write(path, done)
    count = {}
    for r in done["designs"].values():
        count[r["status"]] = count.get(r["status"], 0) + 1
    print(f"{path.name}: {len(done['designs'])} designs, {count}, {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
