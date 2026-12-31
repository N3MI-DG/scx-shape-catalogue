# scx shape catalogue

CAD designs that each test one feature on one kind of shape, built with every version of the [scx](https://github.com/tangency-labs/scx) kernel. The site shows for each design whether it builds, how long that takes, and whether its area or volume changed between versions.

## Where things are

| Folder | What is in it |
|---|---|
| `designs/001`, `002`, … | The `.sc` files, 500 in each folder. The folders have no meaning. |
| `retired` | Designs put on hold in a review. They are not tested and not on the site. |
| `data/designs.json` | What each design is and tests, one line per design |
| `data/results/VERSION.json` | The results of one scx version, one line per design |
| `data/issues.json` | Which scx issue covers which design |
| `data/pictures.json` | What each picture shows |
| `docs/img/designs` | Two pictures of each design, and earlier ones with their scx version in the name |
| `docs`, `theme`, `mkdocs.yml` | The site, made with MkDocs |
| `scripts` | Everything needed to update the data |

## Test another scx version

Install a SolidCraft that includes the new scx, then:

```
scripts/update.sh
git add -A && git commit -m "Results for a new scx version" && git push
```

`update.sh` builds every design, draws the pictures that are needed, and checks that the site builds. It finds out by itself which scx release is in the program. If it can't, name it: `scripts/update.sh --scx 0.5.0`.

**To start again from nothing**, without any earlier version, use `scripts/update.sh --fresh` once. It removes all results and pictures first. If that run is stopped, carry on with `scripts/update.sh`, without `--fresh`.

**Until SolidCraft includes scx**, or to test a release that no SolidCraft has, build a command-line SolidCraft on that release from crates.io first:

```
scripts/build_release.py --check      # the releases, and the SolidCraft that fits each
scripts/build_release.py 0.5.0
scripts/update.sh --cli ~/.local/share/shape-catalogue/0.5.0/bin/solidcraft-cli
```

Leave the computer alone while it runs, plugged in: other work makes the times longer. It needs Linux (WSL counts), [uv](https://docs.astral.sh/uv/) and Chromium. If it is stopped, run it again and it carries on.

The steps can also be run alone:

- `scripts/collect.py`: build and time the designs. `collect.py C0301` tests one again, `--redo` all of them.
- `scripts/pictures.py`: draw pictures, only where needed:
  - the design has none;
  - it started passing: the new pictures replace those of the failure;
  - it stopped passing: the pictures of the pass stay beside the new ones;
  - it still passes with another volume: both stay.
- `scripts/issues.py`: find the scx issues that cover the designs. It reads the issues and comments written by the people named at the top of the script, and links each to the designs whose number (`C0301`) is in the text. So name the designs in a new issue, and the site finds it.
  - An issue that covers a design without naming it: put it in `add` in `data/issues.json`, as `"add":{"1234":["C0301"]}`.
  - An issue that names a design only in passing: put it in `skip`, the same way.
- `scripts/build_release.py`: build the program to test, on an scx release from crates.io.
- `scripts/add_designs.py TABLE.csv`: add designs from a table. Its help lists the columns. `--hold DECISIONS.md` puts the ones a review put on hold in `retired` instead.

## Look at the site on your own computer

```
scripts/preview.sh
```

## Publish it

Push the repository to GitHub with `main` as its branch, then set **Settings → Pages → Source** to **GitHub Actions**. From then on, every push that changes the data, the pictures or the site rebuilds it, and looks up the scx issues again. To refresh only the issues, start the **Site** workflow from the Actions tab. The workflow is `.github/workflows/site.yml`.

GitHub only builds the site. The designs are tested on your own computer.

`scripts/three.min.js` is [three.js](https://threejs.org), under the MIT licence.
