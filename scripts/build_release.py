#!/usr/bin/env python3
"""Build a command-line SolidCraft on an scx release from crates.io, to test it with collect.py.

  build_release.py                newest scx release
  build_release.py 0.5.0          that one
  build_release.py --check        only show which releases there are and which SolidCraft fits each

Not needed once the installed SolidCraft includes scx: collect.py then finds its version by itself.

Until then this takes SolidCraft's scx prototype whose notes name the same scx commit as the release, and changes it
to take scx's crates from crates.io at exactly that version. Two crates are not published, scx-epoch (a cache key)
and scx-forms-clearance (used only by Forms). They come from the release's tag and use the published crates too.

It needs git, cargo, about 30 GB of disk and 1.8 GB of memory for each compile job, and takes a while. The result goes to
~/.local/share/shape-catalogue/VERSION.
"""
import argparse, datetime, json, os, re, shutil, subprocess, sys, urllib.error, urllib.request
from pathlib import Path

SCX, APP = "tangency-labs/scx", "brett19/solidcraft"
UNPUBLISHED = ("scx-epoch", "scx-forms-clearance")
OUT = Path.home() / ".local/share/shape-catalogue"


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "shape-catalogue"}), timeout=30) as r:
        return json.load(r)


def releases():
    """Versions of scx on crates.io, newest first."""
    found = get("https://crates.io/api/v1/crates/scx-brep")["versions"]
    return [v["num"] for v in sorted(found, key=lambda v: v["created_at"], reverse=True) if not v["yanked"]]


def commit(version):
    try:
        return get(f"https://api.github.com/repos/{SCX}/commits/v{version}")["sha"]
    except urllib.error.HTTPError:
        sys.exit(f"{SCX} has no tag v{version}")


def prototypes():
    """[(tag, the scx commit its notes name)], newest first."""
    out = []
    for r in sorted(get(f"https://api.github.com/repos/{APP}/releases?per_page=100"), key=lambda r: r["published_at"] or "", reverse=True):
        m = re.search(r"github\.com/[\w.-]+/scx/commit/([0-9a-f]{8,40})\b", r["body"] or "")
        if m and not r["draft"]:
            out.append((r["tag_name"], m[1]))
    return out


def fits(version, protos):
    sha = commit(version)
    return next((tag for tag, c in protos if sha.startswith(c)), None)


def run(*cmd, cwd=None, env=None):
    print("$", " ".join(map(str, cmd)), flush=True)
    if subprocess.run(list(map(str, cmd)), cwd=cwd, env=env).returncode:
        sys.exit("That failed: see above.")


def checkout(folder, repo, tag):
    if not (folder / ".git").is_dir():
        folder.mkdir(parents=True, exist_ok=True)
        run("git", "init", "-q", folder)
    run("git", "-C", folder, "fetch", "-q", "--no-tags", "--depth", "1", f"https://github.com/{repo}", f"refs/tags/{tag}")
    run("git", "-C", folder, "-c", "advice.detachedHead=false", "checkout", "-q", "--force", "--detach", "FETCH_HEAD")


def use_crates_io(app, scx, version):
    """Point SolidCraft, and the two unpublished crates, at the published ones."""
    f = app / "Cargo.toml"
    text, n = re.subn(r'^(scx-[\w-]+) = \{ path = "\.\./scx/crates/[\w-]+"(.*?)\}', lambda m: m[0] if m[1] in UNPUBLISHED else f'{m[1]} = {{ version = "={version}"{m[2]}}}',
                      f.read_text(encoding="utf-8"), flags=re.M)
    f.write_text(text, encoding="utf-8")
    left = re.findall(r'^(scx-[\w-]+) = .*path = ', text, re.M)
    if n < 20 or set(left) - set(UNPUBLISHED):
        sys.exit(f"{f} is not laid out as expected ({n} scx crates, still from source: {left}): this script needs a change.")
    for c in UNPUBLISHED:
        f = scx / "crates" / c / "Cargo.toml"
        if f.exists():
            f.write_text(re.sub(r'^(scx-[\w-]+) = \{ path = "\.\./[\w-]+"(?:, version = "[^"]*")?', rf'\1 = {{ version = "={version}"', f.read_text(encoding="utf-8"), flags=re.M), encoding="utf-8")


def proven(app, version):
    """Every scx crate the build uses comes from crates.io at this version, but for the unpublished ones."""
    lock = (app / "Cargo.lock").read_text(encoding="utf-8")
    used = re.findall(r'^name = "(scx-[\w-]+)"\nversion = "([^"]+)"\n(source = "registry\+)?', lock, re.M)
    wrong = [f"{n} {v}" for n, v, reg in used if v != version or (not reg and n not in UNPUBLISHED)]
    if wrong or not used:
        sys.exit(f"Not all from crates.io at {version}: {', '.join(wrong) or 'no scx crate found'}")
    print(f"{sum(bool(r) for *_, r in used)} scx crates from crates.io at {version}")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("version", nargs="?")
    a.add_argument("--solidcraft", metavar="TAG", help="this SolidCraft prototype, not the one that fits")
    a.add_argument("--jobs", type=int)
    a.add_argument("--work", type=Path, default=OUT / "source")
    a.add_argument("--check", action="store_true")
    a.add_argument("--resolve", action="store_true", help="stop before compiling, when the crates are found")
    a = a.parse_args()
    protos = prototypes()
    if a.check:
        for v in releases():
            print(f"scx {v}: {fits(v, protos) or 'no SolidCraft prototype names it'}")
        return
    version = a.version or releases()[0]
    tag = a.solidcraft or fits(version, protos)
    if not tag:
        sys.exit(f"No SolidCraft prototype was made with scx {version}. Name one to try with --solidcraft TAG.")
    print(f"scx {version} in {tag}")
    app, scx = a.work / "solidcraft", a.work / "scx"
    checkout(app, APP, tag)
    checkout(scx, SCX, f"v{version}")
    use_crates_io(app, scx, version)
    if subprocess.run(["cargo", "metadata", "--format-version", "1"], cwd=app, stdout=subprocess.DEVNULL).returncode:
        sys.exit("cargo could not find the crates: see above.")
    proven(app, version)
    if a.resolve:
        return
    env = dict(os.environ, CARGO_TARGET_DIR=str(a.work / "target"), CARGO_PROFILE_RELEASE_DEBUG="false", CARGO_PROFILE_RELEASE_LTO="false")
    run("cargo", "build", "--release", "--locked", "-p", "solidcraft-cli", "--bin", "solidcraft-cli", *(["-j", a.jobs] if a.jobs else []), cwd=app, env=env)
    exe = "solidcraft-cli" + (".exe" if os.name == "nt" else "")
    done = OUT / version
    (done / "bin").mkdir(parents=True, exist_ok=True)
    shutil.copy2(a.work / "target/release" / exe, done / "bin" / exe)
    head = subprocess.run(["git", "-C", str(app), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    (done / "BUILD").write_text(f"release {tag}\nsolidcraft {head}\nscx-release {version}\nbuilt {datetime.date.today()}\n")
    print(f"\nBuilt {done / 'bin' / exe}\nTest it:  scripts/update.sh --cli {done / 'bin' / exe}")


if __name__ == "__main__":
    main()
