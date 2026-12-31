#!/usr/bin/env python3
"""Draw two pictures of each design, with the tested feature highlighted.

  pictures.py                only the designs that need it: those without pictures, those that started or stopped
                             passing, and those that pass with another volume
  pictures.py --redo         all of them again
  pictures.py C0301 C0990    only these, again

A design that builds is drawn finished, with what the feature made in orange. One that fails is drawn just before
the failing step, with the picked edges or faces in orange. The outcome is that of the newest version in
data/results, and the installed program (normally that version) makes the shapes. Pictures are only made of what scx
builds: with a program that has solidcore, this draws nothing.

When a design stops passing, or its volume changes, the pictures from before stay too, and its page shows both.

Needs Chromium, which draws with render.html, and numpy.
"""
import argparse, http.server, json, os, re, shutil, subprocess, sys, tempfile, threading, time, urllib.parse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from catalogue import *
from collect import app_version, scx_in

HERE = Path(__file__).resolve().parent
BATCH = 120
VIEWS = ("", "-b")
BLENDS = {"fillet", "chamfer", "vertex_chamfer"}


def snapshot(cli, file, home, off=(), limit=90):
    with tempfile.TemporaryDirectory(dir=home) as own:
        out = os.path.join(own, "s.json")
        cmd = [cli, "export-snapshot", str(file), "--out", out]
        for i in off:
            cmd += ["--suppress", f"F{i}"]
        p = subprocess.run(capped(cmd), env=dict(os.environ, XDG_DATA_HOME=own, XDG_CACHE_HOME=own), capture_output=True, text=True, timeout=limit)
        if not os.path.exists(out):
            raise RuntimeError("no shape: " + p.stderr[-300:])
        return Shape(json.loads(Path(out).read_text(encoding="utf-8")))


class Shape:
    """All bodies of a snapshot as one list of points, faces and edges."""

    def __init__(s, j):
        s.p, s.faces, s.edges = [], [], []
        for b in j["bodies"]:
            o = len(s.p)
            s.p += b["positions"]
            for f in b["faces"]:
                s.faces.append(dict(name=f["name"], body=b["name"], made=f["features"], surface=f["surface"], t=np.array(f["triangles"], int).reshape(-1, 3) + o))
            for e in b["edges"]:
                s.edges.append([i + o for i in e["path"]])
        s.p = np.array(s.p, float).reshape(-1, 3)
        s.size = float(np.linalg.norm(s.p.max(0) - s.p.min(0))) if len(s.p) else 1.0

    def near_edge(s, q):
        def d(path):
            a, b = s.p[path[:-1]], s.p[path[1:]]
            ab = b - a
            t = np.clip(((q - a) * ab).sum(1) / ((ab * ab).sum(1) + 1e-15), 0, 1)
            return np.linalg.norm(a + t[:, None] * ab - q, axis=1).min()
        return min((e for e in s.edges if len(e) > 1), key=d)

    def near_face(s, q):
        q = np.array([q], float)
        return min((i for i, f in enumerate(s.faces) if len(f["t"])), key=lambda i: distance(q, s.p[s.faces[i]["t"]])[0])


def distance(q, tri, chunk=400):
    """Distance from each point to the nearest of the triangles."""
    a, u, v = tri[:, 0], tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    n = np.cross(u, v)
    n /= np.linalg.norm(n, axis=1)[:, None] + 1e-15
    uu, uv, vv = (u * u).sum(1), (u * v).sum(1), (v * v).sum(1)
    det = uu * vv - uv * uv + 1e-18

    def seg(w, d, dd):
        t = np.clip((w * d).sum(2) / (dd + 1e-18), 0, 1)
        return ((w - t[..., None] * d) ** 2).sum(2)
    out = []
    for k in range(0, len(q), chunk):
        w = q[k:k + chunk, None, :] - a[None]
        wu, wv = (w * u).sum(2), (w * v).sum(2)
        y, z = (vv * wu - uv * wv) / det, (uu * wv - uv * wu) / det
        flat = np.where((y >= 0) & (z >= 0) & (y + z <= 1), ((w * n).sum(2)) ** 2, np.inf)
        e = v - u
        best = np.minimum(np.minimum(flat, seg(w, u, uu)), np.minimum(seg(w, v, vv), seg(w - u, e, (e * e).sum(1))))
        out.append(np.sqrt(best.min(1)))
    return np.concatenate(out)


def off_surface(q, tri, tol):
    """Which points are further than tol from all the triangles. Looks cell by cell, only at the triangles near it."""
    lo, hi = tri.min(1) - tol, tri.max(1) + tol
    cell = np.floor((q - q.min(0)) / (max(np.ptp(q, 0).max(), 1e-9) / 24 + 1e-12)).astype(int)
    key = cell @ np.array([1, 64, 4096])
    order = np.argsort(key, kind="stable")
    far = np.ones(len(q), bool)
    for own in np.split(order, np.flatnonzero(np.diff(key[order])) + 1):
        w = q[own]
        near = tri[(lo <= w.max(0)).all(1) & (hi >= w.min(0)).all(1)]
        if len(near):
            far[own] = distance(w, near) > tol
    return far


def same_surface(a, b, tol):
    if a["type"] != b["type"]:
        return False
    for k in a:
        x, y = a[k], b.get(k)
        if k in ("type", "point", "origin", "x_dir", "y_dir"):
            continue
        if isinstance(x, (int, float)) and isinstance(y, (int, float)):
            if abs(x - y) > tol:
                return False
        elif isinstance(x, list) and isinstance(y, list) and len(x) == len(y) == 3 and all(isinstance(c, (int, float)) for c in x + y):
            if np.linalg.norm(np.cross(x, y)) > 1e-4:
                return False
    return True


def changed(after, before):
    """Split the faces of `after` into what was there before and what was not: [(triangles, new?)], and the points."""
    tol = 8e-4 * max(after.size, before.size)
    small = after.size / 70
    P = [after.p]
    n = len(after.p)
    out = []
    for f in after.faces:
        old = [before.p[g["t"]] for g in before.faces if len(g["t"]) and same_surface(f["surface"], g["surface"], tol)]
        if not old or not len(f["t"]):
            out.append((f["t"], True))
            continue
        old = np.concatenate(old)
        new, kept, todo = [], [], f["t"]
        while len(todo):
            pts = np.concatenate(P)
            T = pts[todo]
            m = np.stack([(T[:, 0] + T[:, 1]) / 2, (T[:, 1] + T[:, 2]) / 2, (T[:, 2] + T[:, 0]) / 2], 1)
            q = np.concatenate([T * .98 + T.mean(1)[:, None] * .02, m, T.mean(1)[:, None]], 1)
            off = off_surface(q.reshape(-1, 3), old, tol).reshape(-1, 7)
            long = np.linalg.norm(T - np.roll(T, 1, 1), axis=2).max(1)
            split = off.any(1) & ~off.all(1) & (long > small)
            # a big triangle can hide a small change between the points looked at
            split |= ~off.any(1) & (long > after.size / 12)
            c = off[:, :3]
            mixed = ~split & c.any(1) & ~c.all(1)
            new.append(todo[~split & c.all(1)])
            kept.append(todo[~split & ~c.any(1)])
            if mixed.any():  # cut these where the old face ends
                w, c = todo[mixed], c[mixed]
                alone = np.where(c.sum(1) == 1, c.argmax(1), (~c).argmax(1))
                w = np.stack([w[np.arange(len(w)), (alone + k) % 3] for k in range(3)], 1)
                lone_new = c.sum(1) == 1
                cut = []
                for k in (1, 2):
                    a, b = pts[w[:, 0]].copy(), pts[w[:, k]].copy()
                    for _ in range(9):
                        h = (a + b) / 2
                        same = off_surface(h, old, tol) == lone_new
                        a[same], b[~same] = h[same], h[~same]
                    P.append((a + b) / 2)
                    cut.append(n + np.arange(len(w)))
                    n += len(w)
                tip = np.stack([w[:, 0], *cut], 1)
                rest = np.concatenate([np.stack([cut[0], w[:, 1], w[:, 2]], 1), np.stack([cut[0], w[:, 2], cut[1]], 1)])
                twice = np.concatenate([lone_new, lone_new])
                new += [tip[lone_new], rest[~twice]]
                kept += [tip[~lone_new], rest[twice]]
                pts = np.concatenate(P)
            w = todo[split]
            i = n + 3 * np.arange(len(w))
            P.append(m[split].reshape(-1, 3))
            n += 3 * len(w)
            todo = np.concatenate([np.stack(x, 1) for x in ((w[:, 0], i, i + 2), (i, w[:, 1], i + 1), (i + 2, i + 1, w[:, 2]), (i, i + 1, i + 2))]) if len(w) else w
        out += [(np.concatenate(new), True), (np.concatenate(kept), False)]
    return np.concatenate(P), [(t, k) for t, k in out if len(t)]


def area(p, t):
    T = p[t]
    return float(np.linalg.norm(np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0]), axis=1).sum() / 2)


def scene(s, p, faces, sf, se=(), blend=(), **more):
    segs, picked = [], []
    for e in s.edges:
        for a, b in zip(e, e[1:]):
            segs.append([a, b])
    for e in se:
        for a, b in zip(e, e[1:]):
            picked.append(len(segs))
            segs.append([a, b])
    return dict(p=[[round(float(x), 4) for x in q] for q in p], f=[dict(t=np.asarray(t).ravel().tolist()) for t in faces], s=segs, se=picked,
                sf=sorted(sf), blend=sorted(blend), diag=s.size, **more)


def finished(cli, d, doc, home):
    """The finished part, with what the last tested step made in orange."""
    file = ROOT / d["file"]
    kinds = {x["id"]: x["type"] for x in doc["features"]}
    last = d["steps"][-1]
    s = snapshot(cli, file, home)
    made = lambda f: f["made"][:1] == [last]
    sf = [i for i, f in enumerate(s.faces) if made(f)] if kinds[last] not in ("mirror", "pattern") else []
    sf = sf or [i for i, f in enumerate(s.faces) if last in f["made"]]
    faces, p, whole = [f["t"] for f in s.faces], s.p, False
    blend = [i for i, f in enumerate(s.faces) if f["made"] and f["made"][0] in d["steps"][:-1] and kinds[f["made"][0]] in BLENDS]
    if not sf and kinds[last] != "scale":
        after = [x["id"] for x in doc["features"]]
        try:
            before = snapshot(cli, file, home, after[after.index(last):])
            p, parts = changed(s, before)
            total = area(p, np.concatenate([t for t, _ in parts]))
            new = area(p, np.concatenate([t for t, k in parts if k] or [np.zeros((0, 3), int)]))
            if 1e-5 * total < new < .97 * total:
                faces, sf, blend = [t for t, _ in parts], [i for i, (_, k) in enumerate(parts) if k], []
        except (RuntimeError, subprocess.TimeoutExpired):
            pass
    whole = not sf
    return scene(s, p, faces, sf, blend=blend, whole=whole, type=kinds[last], err="", kind="result")


def unfinished(cli, d, doc, r, home):
    """The part just before the failing step, with what that step was given in orange."""
    file = ROOT / d["file"]
    F = doc["features"]
    bad = r.get("failed_id") or d["steps"][-1]
    k = next(i for i, x in enumerate(F) if x["id"] == bad)
    f = F[k]
    off = [x["id"] for x in F[k:]]
    tool = f["type"] in ("box", "cylinder", "sphere", "torus", "cone", "revolve", "extrude", "loft", "sweep") and f.get("operation") not in (None, "new_body")
    if tool:  # a shape that would not go together with the part: show both, side by side
        with tempfile.NamedTemporaryFile(suffix=".sc", dir=home) as t:
            write_design(t.name, dict(doc, features=[*F[:k], dict(f, operation="new_body")]))
            s = snapshot(cli, t.name, home)
    else:
        s = snapshot(cli, file, home, off)
    se = [s.near_edge(np.array(q, float)) for q in (f.get("edges") or []) + (f.get("path_edges") or []) if isinstance(q, list)]
    sf, mark = [], None
    picks = list(f.get("faces") or [])
    one = f.get("face")
    picks += [one] if isinstance(one, list) else [one["at"]] if isinstance(one, dict) and "at" in one else []
    if f["type"] == "hole":
        q, v = np.array(f["position"], float), np.array(f["direction"], float)
        line = q + np.linspace(-.01, 40, 800)[:, None] * v
        all_t = s.p[np.concatenate([x["t"] for x in s.faces])]
        mark = line[int(np.argmax(distance(line, all_t) < .06))].tolist()
        picks.append(mark)
    if not se:
        sf = [s.near_face(q) for q in picks if isinstance(q, list)]
    if tool:
        sf = [i for i, x in enumerate(s.faces) if x["made"][:1] == [bad]]
    if f["type"] == "combine":
        sf = [i for i, x in enumerate(s.faces) if x["body"] in f["tools"]]
    if f["type"] == "thicken":
        sf = [i for i, x in enumerate(s.faces) if x["body"] in f["bodies"]]
    if f["type"] == "pattern":
        sf = [i for i, x in enumerate(s.faces) if x["made"][:1] == f.get("features", [])[:1]]
    kinds = {x["id"]: x["type"] for x in F}
    earlier = {x["id"] for x in F[:k] if x["type"] in BLENDS}
    blend = [i for i, x in enumerate(s.faces) if x["made"] and x["made"][0] in earlier]
    return scene(s, s.p, [x["t"] for x in s.faces], set(sf), se, blend, whole=not se and not sf, type=kinds[bad], err=r.get("error") or "", mark=mark, kind="input")


def outcome(r):
    """What the pictures depend on: finished part or failing step, and the shape."""
    if r["status"] in ("pass", "wrong"):
        return dict(kind="result", volume=r["volume"])
    return dict(kind="input", at=r.get("failed_id"))


def reason(i, have, r):
    """Why a design needs new pictures, or nothing: only when it has none, when it starts or stops passing, or when
    it passes with another volume."""
    if not have or not all((PICTURES / f"{i}{k}.webp").is_file() for k in VIEWS):
        return "no pictures yet"
    was, now = have["status"] == PASS, r["status"] == PASS
    if was != now:
        return "now passes" if now else "no longer passes"
    if was and differs(have["volume"], r["volume"]):
        return "volume changed"


def keep(i, have, r, version):
    """The earlier pictures to go on showing beside the new ones, oldest first: a pass before a failure, or a pass
    with another volume. Their files get the version in their name. A failure that is fixed isn't kept."""
    old = list(have.get("earlier", ()))
    if have["status"] == PASS and have["version"] != version and (r["status"] != PASS or differs(have["volume"], r["volume"])):
        for k in VIEWS:
            shutil.copyfile(PICTURES / f"{i}{k}.webp", PICTURES / f"{i}.{have['version']}{k}.webp")
        old.append({k: v for k, v in have.items() if k != "earlier"})
    if r["status"] == PASS and old and not differs(old[-1]["volume"], r["volume"]):
        old.pop()  # passes again with the same shape as then
    return old


def tidy(i, have):
    """Remove the files of earlier pictures that are no longer shown."""
    shown = {f"{i}.{e['version']}{k}.webp" for e in have.get("earlier", ()) for k in VIEWS}
    for f in PICTURES.glob(f"{i}.*.webp"):
        if f.name not in shown:
            f.unlink()


class Draw:
    """Serves the scenes to headless Chromium, which sends the pictures back."""

    def __init__(s, jobs):
        s.tmp = Path(tempfile.mkdtemp(prefix="shape-pictures-"))
        s.jobs, s.info, s.errors, s.done = jobs, {}, {}, 0
        me = s

        class H(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def translate_path(self, path):
                n = os.path.basename(urllib.parse.urlparse(path).path)
                return str((me.tmp if n.startswith("C") else HERE) / n)

            def do_POST(self):
                n = os.path.basename(urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)["n"][0])
                b = self.rfile.read(int(self.headers["Content-Length"]))
                if n == "done":
                    me.done += 1
                elif n.endswith(".webp"):
                    (PICTURES / n).write_bytes(b)
                elif n.endswith(".json"):
                    me.info[n[:-5]] = json.loads(b)
                elif n.endswith(".err"):
                    me.errors[n[:-4]] = b.decode()
                self.send_response(200)
                self.end_headers()
        s.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.server.serve_forever, daemon=True).start()

    def draw(s, ids):
        s.done = 0
        ids = sorted(ids, key=lambda i: -(s.tmp / f"{i}.json").stat().st_size)
        n = min(s.jobs, len(ids))
        chrome = next(filter(None, map(shutil.which, ("chromium", "google-chrome", "chromium-browser"))))
        gl = os.environ.get("GL", "--use-angle=vulkan --enable-features=Vulkan").split()
        run = [subprocess.Popen([*(["nice"] if shutil.which("nice") else []), chrome, "--headless=new", f"--user-data-dir={s.tmp}/chrome{k}", "--no-first-run", "--ignore-gpu-blocklist", "--enable-unsafe-swiftshader", "--enable-gpu", *gl,
                                 "--disable-background-networking", f"http://127.0.0.1:{s.server.server_port}/render.html?c=" + ",".join(ids[k::n])],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for k in range(n)]
        end = time.time() + 60 + 5 * len(ids)
        while s.done < n and time.time() < end:
            time.sleep(.2)
        for p in run:
            p.terminate()
            p.wait()

    def close(s):
        s.server.shutdown()
        shutil.rmtree(s.tmp, ignore_errors=True)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("only", nargs="*")
    a.add_argument("--cli", default=program())
    a.add_argument("--scx", metavar="VERSION", help="the scx in the program, as for collect.py")
    a.add_argument("--redo", action="store_true")
    a.add_argument("--jobs", type=int, default=max(2, min(5, RAM_MB // 6000, (os.cpu_count() or 2) // 2)))
    a.add_argument("--results", type=Path, help="another results file than the newest")
    a = a.parse_args()
    if not a.cli:
        sys.exit("No solidcraft-cli is installed: give the program with --cli.")
    if not scx_in(a.cli, app_version(a.cli), a.scx):
        print("No pictures to draw: this SolidCraft has solidcore, and the pictures are of what scx builds.")
        return
    D = designs()
    newest = read(a.results) if a.results else versions()[-1]
    R = newest["designs"]
    have = read(DATA / "pictures.json", {"designs": {}})["designs"]
    version = newest["version"]["id"]
    why = {i: "asked for" if a.only or a.redo else reason(i, have.get(i), R[i]) for i in a.only or sorted(D) if i in R}
    todo = [i for i in why if why[i]]
    PICTURES.mkdir(parents=True, exist_ok=True)
    print(f"{len(todo)} designs to draw, as built by {name(newest['version'])}", *(f"  {w}: {n}" for w, n in Counter(filter(None, why.values())).items()), sep="\n", flush=True)
    failed, t0 = {}, time.time()
    draw = Draw(a.jobs)

    def shape(i):
        d = D[i]
        try:
            doc = document(ROOT / d["file"])
            note = {}
            try:
                o = finished(a.cli, d, doc, draw.tmp) if outcome(R[i])["kind"] == "result" else unfinished(a.cli, d, doc, R[i], draw.tmp)
            except (RuntimeError, subprocess.TimeoutExpired):  # the program makes the part, but no mesh of it
                if outcome(R[i])["kind"] != "result":
                    raise
                o, note = unfinished(a.cli, d, doc, R[i], draw.tmp), dict(kind="input", no_mesh=True)
            (draw.tmp / f"{i}.json").write_text(json.dumps(o))
            return i, dict(note, whole=o["whole"], edges=bool(o["se"]), many=len(o["sf"]) > 1 or len(o["se"]) > 1, type=o["type"])  # not all of it: 120 shapes take over 1 GB
        except Exception as e:
            failed[i] = f"{type(e).__name__}: {e}"[:300]
    try:
        for k in range(0, len(todo), BATCH):
            with ThreadPoolExecutor(a.jobs) as pool:
                ready = dict(filter(None, pool.map(shape, todo[k:k + BATCH])))
            earlier = {i: keep(i, have[i], R[i], version) if i in have and reason(i, have[i], R[i]) != "no pictures yet" else have.get(i, {}).get("earlier", []) for i in ready}
            if ready:
                draw.draw(ready)
            for i, o in ready.items():
                (draw.tmp / f"{i}.json").unlink()
                if i in draw.info:
                    v = draw.info[i]
                    have[i] = dict({**outcome(R[i]), "version": version, "status": R[i]["status"], "volume": R[i].get("volume"), **o}, blend=bool(v.get("blue")),
                                   hidden=v["visible"] < .98, second=v.get("b"), point=bool(v.get("pt")))
                    if earlier[i]:
                        have[i]["earlier"] = earlier[i]
                else:
                    failed[i] = draw.errors.get(i, "not drawn in time")[:300]
                tidy(i, have.get(i, {}))
            write(DATA / "pictures.json", {"designs": have})
            print(f"{min(k + BATCH, len(todo))} of {len(todo)}, {time.time() - t0:.0f} s", flush=True)
    finally:
        draw.close()
    for i, e in failed.items():
        print(i, e)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
