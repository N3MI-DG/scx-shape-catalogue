#!/usr/bin/env python3
"""Find the scx issues that cover the designs, and write them to data/issues.json.

  issues.py

An issue covers the designs whose number (C0301) is in its text, or in a comment on it, written by one of PEOPLE.
Two lists in data/issues.json are kept and can be changed by hand, both as {"issue number": ["C0301", ...]}:
  add   designs an issue covers without naming them, such as an issue by somebody else
  skip  designs an issue names only in passing

Needs a GitHub login to read with: the program gh, or a token in GITHUB_TOKEN. It only reads.
"""
import datetime, json, os, re, subprocess, sys, urllib.error, urllib.request
from catalogue import DATA, designs, read, versions, write

SCX = "tangency-labs/scx"
PEOPLE = ["N3MI-DG"]
COMMENTS = "comments(first:100,after:$c){pageInfo{hasNextPage endCursor}nodes{author{login}body}}"
SEARCH = "query($q:String!,$a:String,$c:String){search(query:$q,type:ISSUE,first:40,after:$a){issueCount pageInfo{hasNextPage endCursor}nodes{...on Issue{id number title state stateReason closedAt author{login}body " + COMMENTS + "}}}}"
MORE = "query($id:ID!,$c:String){node(id:$id){...on Issue{" + COMMENTS + "}}}"


def token():
    for k in ("GITHUB_TOKEN", "GH_TOKEN"):
        if os.environ.get(k):
            return os.environ[k]
    try:
        return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True).stdout.strip()
    except OSError:
        return ""


def ask(key, query, **values):
    r = urllib.request.Request("https://api.github.com/graphql", json.dumps(dict(query=query, variables=values)).encode(),
                               {"Authorization": f"bearer {key}", "User-Agent": "shape-catalogue"})
    try:
        with urllib.request.urlopen(r, timeout=40) as f:
            got = json.load(f)
    except (OSError, ValueError) as e:
        sys.exit(f"GitHub did not answer: {e}. data/issues.json is as it was.")
    if got.get("errors"):
        sys.exit(f"GitHub refused: {got['errors'][0]['message']}. data/issues.json is as it was.")
    return got["data"]


def found(key, person):
    """Every scx issue the person wrote or commented on, with the text that person wrote there."""
    after = None
    while True:
        page = ask(key, SEARCH, q=f"repo:{SCX} is:issue involves:{person}", a=after)["search"]
        if page["issueCount"] > 1000:
            sys.exit("GitHub lists no more than 1000 issues for one search: split it up in found().")
        for n in filter(None, page["nodes"]):
            c = n["comments"]
            said = [n, *c["nodes"]]
            while c["pageInfo"]["hasNextPage"]:
                c = ask(key, MORE, id=n["id"], c=c["pageInfo"]["endCursor"])["node"]["comments"]
                said += c["nodes"]
            yield n, " ".join(t["body"] for t in said if t["author"] and t["author"]["login"] == person)
        if not page["pageInfo"]["hasNextPage"]:
            return
        after = page["pageInfo"]["endCursor"]


def main():
    key = token()
    if not key:
        sys.exit("Log in with 'gh auth login', or put a token in GITHUB_TOKEN, to look the issues up. data/issues.json is as it was.")
    have, old = designs(), read(DATA / "issues.json", {})
    add, skip = old.get("add", {}), old.get("skip", {})
    about, covers = {}, {}
    for person in PEOPLE:
        for n, text in found(key, person):
            k = str(n["number"])
            about[k] = n
            covers.setdefault(k, set()).update(re.findall(r"\bC\d{4}\b", text))
    owner, name = SCX.split("/")
    for k, ids in add.items():
        covers.setdefault(k, set()).update(ids)
        if k not in about:
            got = ask(key, "query($o:String!,$r:String!,$n:Int!){repository(owner:$o,name:$r){issue(number:$n){title state stateReason closedAt}}}", o=owner, r=name, n=int(k))
            about[k] = got["repository"]["issue"]
    issues = {}
    for k in sorted(covers, key=int):
        ids = sorted((covers[k] - set(skip.get(k, []))) & have.keys())
        if ids:
            n = about[k]
            issues[k] = dict(title=n["title"], state=n["state"].lower(), designs=ids)
            if n["state"] == "CLOSED":
                issues[k].update(closed=n["closedAt"], reason=(n["stateReason"] or "").lower())
    # when the source of each tested version was made: it comes out later, so an issue closed in between is not fixed in it
    source = {}
    for v in versions():
        if v["version"].get("scx_commit"):
            got = ask(key, "query($o:String!,$r:String!,$c:GitObjectID!){repository(owner:$o,name:$r){object(oid:$c){...on Commit{committedDate}}}}", o=owner, r=name, c=v["version"]["scx_commit"])
            if got["repository"]["object"]:
                source[v["version"]["id"]] = got["repository"]["object"]["committedDate"]
    write(DATA / "issues.json", {"repo": SCX, "checked": datetime.date.today().isoformat(), "add": add, "skip": skip, "source": source, "issues": issues})
    print(f"{len(issues)} issues cover {len({i for n in issues.values() for i in n['designs']})} designs")


if __name__ == "__main__":
    main()
