"""MkDocs hook: makes one page per design, and gives the page templates their data. MkDocs runs it by itself."""
import json, os, re, sys, subprocess
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogue as cat
from mkdocs.structure.files import File

S = {}
KIND = {"fillet": "fillet", "chamfer": "chamfer", "vertex_chamfer": "corner cut"}
OPEN = {"shell": "Faces to leave open", "hole": "Face to drill", "offset_face": "Faces to move", "transform_face": "Face to move", "draft": "Face to tilt",
        "delete_face": "Faces to delete", "thread": "Face to thread", "emboss": "Wall for the pad or letters", "dome": "Face to dome",
        "thicken": "Wall to thicken", "pattern": "Shape to copy", "combine": "Second body", "pipe": "Edge to follow"}


def when(ms, status="pass"):
    if status == "timeout":
        return f"over {ms / 1000:.0f} s"
    if ms < 10:
        return f"{ms:.1f} ms"
    if ms < 1000:
        return f"{ms:.0f} ms"
    if ms >= 600_000:
        return f"{ms / 60000:.0f} min"
    return f"{ms / 1000:.2f} s" if ms < 10000 else f"{ms / 1000:.1f} s"


def number(x):
    return "" if x is None else f"{x:,.2f}".replace(",", "\u202f")


def change(new, by):
    share = by / (new - by) * 100
    return f"{'+' if by > 0 else '−'}{abs(share):.2g} %"


def day(iso):
    y, m, d = iso[:10].split("-")
    return f"{int(d)} {'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()[int(m) - 1]} {y}"


def legend(p):
    """What the colours in the pictures mean."""
    if not p:
        return []
    if p["kind"] == "result":
        if p["whole"]:
            out = [("whole", "The feature changed the whole body")]
        else:
            out = [("sel", "Made or changed by the tested feature" + (". Faint where it is hidden behind the part" if p["hidden"] else ""))]
    elif p["whole"]:
        out = [("whole", "The whole body is the target")]
    else:
        text = ("Picked edges" if p["many"] else "Picked edge") if p["edges"] and p["type"] != "pipe" else OPEN.get(p["type"], "Second shape")
        out = [("sel", text + (". Faint where it is hidden behind the part" if p["hidden"] else ""))]
    if p["blend"]:
        out.append(("blue", "Fillet or chamfer from an earlier step"))
    if p["point"]:
        out.append(("ring", "Where the hole starts" if p["type"] == "hole" else "Spot named in the error"))
    return out


def captions(p):
    if not p:
        return "", ""
    first = "The finished part" if p["kind"] == "result" else "The part just before the failing step"
    if p.get("no_mesh"):
        first = "The part just before the tested step, because SolidCraft could not make a picture of the finished one"
    second = {"close": "Close-up", "point": "Close-up of where the hole starts" if p["type"] == "hole" else "Close-up of the spot named in the error",
              "blend": "From the side of the earlier fillets", "other": "From the other side"}.get(p["second"], "Second view")
    return first, second


def compare(i, p, history):
    """The earlier pictures and the current one, oldest first, each with the versions it stands for."""
    if not p or not p.get("earlier"):
        return []
    order = [r["version"]["id"] for r in history]
    out = []
    for e in [*p["earlier"], p]:
        ok, k = e["status"] == cat.PASS, order.index(e["version"]) if e["version"] in order else None
        last = k
        while k is not None and last + 1 < len(order) and history[last + 1]["ok"] == ok and not (ok and cat.differs(history[last + 1]["volume"], e["volume"])):
            last += 1
        out.append(dict(file=i if e is p else f"{i}.{e['version']}", status=e["status"], ok=ok, volume=e["volume"] if ok else None, captions=captions(e), legend=legend(e),
                        versions=f"scx {e['version']}" + (f" to {order[last]}" if last != k else "")))
    return out


def covering(i):
    """The scx issues that cover a design, open ones first. For a closed one: was it closed after the source of the version tested last was made?"""
    out = []
    v = S["V"][-1]["version"] if S["V"] else {}
    made = S["source"].get(v.get("id")) or v.get("scx_date") or ""
    for k, n in S["issues"].items():
        if i in n["designs"]:
            out.append(dict(n, number=int(k), open=n["state"] == "open", later=n.get("closed", "") > made))
    return sorted(out, key=lambda n: (not n["open"], n["number"]))


def times(ratio):
    """How many times faster, from solidcore's time as a multiple of scx's."""
    r = max(ratio, 1 / ratio)
    return f"{r:,.0f}" if r >= 9.95 else f"{r:.1f}"


def against(D):
    """The newest scx beside the newest solidcore: what each design came to, and the numbers of the comparison page."""
    V, K = S["V"], S["K"]
    if not V or not K:
        return {}, None
    cells = cat.versus(V[-1]["designs"], K[-1]["designs"])
    cells = {i: c for i, c in cells.items() if i in D}

    def groups(key):
        names = {t for i in cells for t in D[i][key]}
        out = [dict(cat.tally([c for i, c in cells.items() if t in D[i][key]]), name=t) for t in names]
        return sorted((g for g in out if g["n"]), key=lambda g: (-g["n"], g["name"]))
    all_ = cat.tally(list(cells.values()))
    timed = {i: c["ratio"] for i, c in cells.items() if c["ratio"]}
    a, b, c = cat.TIMES
    steps = [(c, None), (b, c), (a, b)]
    words = lambda lo, hi: f"{lo:g} to {hi:g} times" if hi else f"over {lo:g} times"
    count = lambda lo, hi, r: sum(lo <= x and (hi is None or x < hi) for x in r)
    spread = [dict(who="scx", text=words(*s), n=count(*s, timed.values())) for s in steps]
    spread += [dict(who="", text="About the same", n=sum(1 / a < r < a for r in timed.values()))]
    spread += [dict(who="solidcore", text=words(*s), n=count(*s, [1 / r for r in timed.values()])) for s in steps[::-1]]
    gap = lambda c: max(abs(c["b"][k] - c["a"][k]) / max(abs(c["a"][k]), 1e-9) for k in ("area", "volume"))
    top = lambda who: sorted((i for i in timed if cells[i]["faster"] == who), key=lambda i: abs(cells[i]["a"]["ms"] - cells[i]["b"]["ms"]), reverse=True)[:8]
    return cells, dict(all=all_, features=groups("features"), shapes=groups("shapes"), spread=spread, most=max([s["n"] for s in spread] + [1]), timed=len(timed),
                       scx=V[-1]["version"], core=K[-1]["version"], top_scx=top("scx"), top_core=top("solidcore"),
                       other=sorted((i for i, c in cells.items() if c["kind"] == "shape"), key=lambda i: -gap(cells[i])), unlike=[i for i, c in cells.items() if c["kind"] == "unlike"])


def progress(tested, D, ids):
    """Everything on the highlights page."""
    H = cat.highlights(tested)
    short = [h["version"]["id"] for h in H]
    grid = []
    for f in sorted({f for d in D.values() for f in d["features"]}):
        cells = []
        for v in tested:
            r = [v["designs"][i]["status"] == cat.PASS for i in ids if f in D[i]["features"] and i in v["designs"]]
            cells.append((sum(r), len(r), int(100 * sum(r) / len(r)) if r else None))
        grid.append((f, cells))
    grid.sort(key=lambda g: -g[1][-1][1])
    runs = [[v["designs"][i]["status"] == cat.PASS for v in tested if i in v["designs"]] for i in ids]
    runs = [r for r in runs if r]
    work = cat.same_work(tested)
    speed = lambda h, k, s: None if not h["speed"] else round(s * h["speed"][k] / 1000, 3)
    charts = [
        dict(id="ok", type="line", unit="", x=short, series=[dict(name="Designs that build", y=[h["ok"] for h in H])]),
        dict(id="flow", type="updown", unit="", x=short, up="Now build", down="No longer build", ups=[len(h["fixed"]) if h["before"] else None for h in H], downs=[len(h["broken"]) if h["before"] else None for h in H], none="The first version"),
        dict(id="speed", type="updown", unit="s", x=short, up="Time saved", down="Time lost", ups=[speed(h, "saved", 1) for h in H], downs=[speed(h, "lost", 1) for h in H],
             upn=[h["speed"] and len(h["speed"]["faster"]) for h in H], downn=[h["speed"] and len(h["speed"]["slower"]) for h in H], none="The first version"),
        dict(id="work", type="line", unit="s", x=short, zero=True, series=[dict(name=f"{work[0]:,} designs", y=[round(y / 1000, 3) for y in work[1]])])] if len(H) > 1 else []
    charts = [c for c in charts if (c["type"] == "line" and c["series"]) or (c["type"] == "updown" and any(u is not None for u in c["ups"]))]
    return dict(H=H, now=H[-1] if H else None, grid=grid, charts={c["id"]: c for c in charts}, short=short, work=work[0], always=sum(all(r) for r in runs), never=sum(not any(r) for r in runs),
                wavering=sum(sum(a != b for a, b in zip(r, r[1:])) > 1 for r in runs))


def load():
    D, V, P = cat.designs(), cat.versions(), cat.read(cat.DATA / "pictures.json", {"designs": {}})["designs"]
    ids = sorted(D)
    history = {i: cat.history(i, V) for i in ids}
    now = {i: (h[-1] if h and V and h[-1]["version"] is V[-1]["version"] else None) for i, h in history.items()}

    def groups(key):
        out = {}
        for i in ids:
            for t in D[i][key]:
                g = out.setdefault(t, dict(name=t, n=0, ok=0, bad=0, thumb=None, own=None))
                g["n"] += 1
                ok = bool(now[i] and now[i]["ok"])
                g["ok"] += ok
                g["bad"] += bool(now[i] and not ok)
                if ok and i in P and not P[i]["whole"] and (g["thumb"] is None or (not g["own"] and D[i][key] == [t])):
                    g["thumb"], g["own"] = i, D[i][key] == [t]
        return sorted(out.values(), key=lambda g: (-g["n"], g["name"]))

    def summaries(V, history):
        out = []
        for n, v in enumerate(V):
            rows = {i: next((r for r in history[i] if r["version"] is v["version"]), None) for i in ids}
            rows = {i: r for i, r in rows.items() if r}
            ok = [r["ms"] for r in rows.values() if r["ok"]]
            status = {}
            for r in rows.values():
                if not r["ok"]:
                    status[r["status"]] = status.get(r["status"], 0) + 1
            out.append(dict(v["version"], name=cat.name(v["version"]), kernel=cat.kernel(v["version"]), n=len(rows), ok=len(ok), status=status,
                            passing_ms=sum(ok), fixed=[i for i, r in rows.items() if r["turned"] == "fixed"], broken=[i for i, r in rows.items() if r["turned"] == "broken"],
                            changed=[i for i, r in rows.items() if r["flag"]], first=n == 0, slow=sorted((i for i in rows if rows[i]["ok"]), key=lambda i: -rows[i]["ms"])[:8], rows=rows))
        return out
    tested = summaries(V, history)
    K = cat.versions(cat.SOLIDCORE)
    core_history = {i: cat.history(i, K) for i in ids}
    found = cat.read(cat.DATA / "issues.json", {})
    S.update(issues=found.get("issues", {}), issues_repo=found.get("repo"), source=found.get("source", {}), V=V, K=K, core_history=core_history, core_tested=summaries(K, core_history))
    S["cells"], S["against"] = against(D)
    issues = {i: covering(i) for i in ids}
    S.update(issue=issues, unreported=[i for i in ids if now[i] and not now[i]["ok"] and not issues[i]], progress=progress(V, D, ids), D=D, V=V, P=P, ids=ids, at={i: n for n, i in enumerate(ids)}, history=history, now=now, tested=tested, features=groups("features"), shapes=groups("shapes"))


def origin():
    """OWNER/REPO of the git remote, so that a preview has the same links as the site on GitHub."""
    try:
        url = subprocess.run(["git", "-C", str(cat.ROOT), "remote", "get-url", "origin"], capture_output=True, text=True).stdout.strip()
    except OSError:
        return None
    m = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", url)
    return m and m[1]


def on_config(config):
    built_there = os.environ.get("GITHUB_REPOSITORY")
    repo = built_there or origin()
    if repo and not config.repo_url:
        config.repo_url = f"https://github.com/{repo}"
    if built_there and not config.site_url:
        owner, name = repo.split("/")
        config.site_url = f"https://{owner.lower()}.github.io/" + ("" if name.lower() == f"{owner.lower()}.github.io" else f"{name}/")
    if not any(cat.SOLIDCORE.glob("*.json")):  # nothing to compare with yet
        config.nav = [n for n in config.nav if "compare.md" not in n.values()]
    config.extra["branch"] = os.environ.get("GITHUB_REF_NAME") or "main"
    return config


def on_files(files, config):
    load()
    for i in S["ids"]:
        d = S["D"][i]
        about = f"{i}: {d['title']}. {d['test']}"
        files.append(File.generated(config, f"designs/{i.lower()}.md", content=f"---\ntitle: {json.dumps(i + ' ' + d['title'], ensure_ascii=False)}\ndescription: {json.dumps(about, ensure_ascii=False)}\ntemplate: design.html\n---\n"))
    names = {k: sorted({t for d in S["D"].values() for t in d[k]}) for k in ("features", "shapes", "tests", "pairs")}
    at = {k: {t: n for n, t in enumerate(v)} for k, v in names.items()}
    s = (S["progress"]["now"] or {}).get("speed") or dict(faster=(), slower=())
    speed = lambda i: "faster" if i in s["faster"] else "slower" if i in s["slower"] else ""
    rows = []
    for i in S["ids"]:
        d, r, c = S["D"][i], S["now"][i], S["cells"].get(i)
        rows.append([i, d["title"], r["status"] if r else "", round(r["ms"], 1) if r else 0, *([at[k][t] for t in d[k]] for k in names), int(bool(r and r["flag"])), r["turned"] if r else "", int(i in S["P"]), speed(i), [n["number"] if n["open"] else -n["number"] for n in S["issue"][i]], [c["b"]["status"], round(c["b"]["ms"], 1), c["kind"], c["faster"]] if c else 0])
    files.append(File.generated(config, "designs.json", content=json.dumps(dict(names=names, status=cat.STATUS, issues=bool(S["issues"]), designs=rows), ensure_ascii=False, separators=(",", ":"))))
    return files


def rate(ok, n, places=0):
    """Share that passes, rounded down so that 100 % means all of them."""
    k = 10 ** places
    return f"{ok * 100 * k // n / k:.{places}f} %" if n else ""


def on_env(env, config, files):
    env.filters.update(vname=cat.name, thousands=lambda n: f"{n:,}", when=when, number=number, day=day, q=lambda s: quote(s, safe=""), status=lambda s: cat.STATUS.get(s, s), words=lambda s: re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s).capitalize())
    env.globals.update(change=change, rate=rate, times=times)
    return env


def on_page_context(context, page, config, nav):
    context["S"] = S
    context["core"] = S["core_tested"][-1] if S["core_tested"] else None
    context["latest"] = S["tested"][-1] if S["tested"] else None
    context["repo"] = (config.repo_url or "").rstrip("/")
    m = re.fullmatch(r"designs/(c\d+)\.md", page.file.src_uri)
    if m:
        i = m[1].upper()
        n, ids, d, p = S["at"][i], S["ids"], S["D"][i], S["P"].get(i)
        rows = S["history"][i][::-1]
        why = d.get("why") or {}
        strip = lambda t: re.sub(r"\s+", " ", t or "").strip()
        explain = why.get("text") if rows and not rows[0]["ok"] and why and (strip(why["error"]) == strip(rows[0].get("error")) or (not why["error"] and rows[0]["status"] == "timeout") or rows[0]["status"] == "wrong") else None
        context.update(i=i, d=d, p=p, rows=rows, now=rows[0] if rows else None, prev=ids[n - 1] if n else None, next=ids[n + 1] if n + 1 < len(ids) else None,
                       legend=legend(p), captions=captions(p), compare=compare(i, p, rows[::-1]), explain=explain, cell=S["cells"].get(i), core_rows=S["core_history"][i][::-1], issues=S["issue"][i], n=n + 1, count=len(ids))
    return context
