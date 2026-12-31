---
title: About
---
# About the catalogue

Each design is a small CAD part with one feature, or a short chain of features, applied where its shapes meet: a fillet on the edge between a ring and a plate, or a shell of a twisted column. Every design is built from nothing with each version of [scx](https://github.com/tangency-labs/scx), the kernel under test, through SolidCraft.

## What the results mean

- **Pass**: every step was built, the result is a closed solid, and SolidCraft's own check found no fault in it.
- **Fail**: a step was refused. The error text is shown as the program gave it.
- **Fail: wrong shape**: it reports success, but the shape is wrong. This is only checked where the right answer is known: the result must be a closed solid, and taking a fillet away again must give back the volume from before it.
- **Fail: never finishes**: stopped after the time limit.

A pass does not prove that the shape is exactly right. Area and volume are recorded so that a change between versions shows up.

## scx and solidcore

The official SolidCraft still has another kernel, solidcore. Until it includes scx, both are tested on the same computer, and the [comparison](compare.md) sets the newest results of each side by side. A design's page shows both too.

The two come to a rounded surface in different ways, so their area and volume count as the same when they differ by less than 0.01 %. A difference a little above that can still come from the fitting. With a large one, at least one of the shapes is wrong, but the comparison does not say which.

A few designs use a setting that the official SolidCraft does not know yet. It skips the setting and builds something else, so these designs are left out of the comparison and of the solidcore graphs.

The designs were saved with scx, and solidcore names some edges and faces differently. When it cannot find a picked edge or face by its name, the design is built again with the points that are stored with the picks. The page of the design says so. If solidcore's shape is a little different at that step, a point can land on another edge, so read a different area or volume on such a design with care.

Everything else on this site, such as the pictures, the highlights and the lists by feature and shape, is about scx.

## Issues

A design that fails links to the scx issue that covers it, open or closed. **No issue** means that nobody has reported the failure to scx as far as this site knows. The [list of designs](browse.md) can show only those.

An issue can be closed while the design still fails, because the fix is not in the version that was tested. The design's page says whether the issue was closed before or after the source of that version was made.

## Time

The time is for the tested steps only, not for the plain shapes under them. For a failure it is the time until the program gave up. The page of a design has the time of every step.

Designs that build in under 3 seconds are built three times, and the middle time is kept.

The [speed page](speed.md) has a graph for each kind of feature and each kernel, with a dot for every design, to show which ones take long.

The **median time** is that of the design in the middle when they are sorted by time: half are faster and half are slower. Unlike the mean, a few very slow designs hardly move it.

On the [highlights page](highlights.md) a design counts as faster or slower when its time moved by more than 10 % and more than 5 milliseconds, and only if both versions build it. Smaller differences are normal from one run to the next.

## Changed area or volume

Two versions that both build a design should give the same shape. If its area or volume differs by more than 0.001 % from the last version that built it, the design is marked **Shape changed**. A design that starts or stops building is not marked, because its shape is expected to change.

For a failed design, the area and volume are those of the part without the failed step.

## Pictures

A design that builds is shown finished, with what the tested feature made in orange. One that fails is shown just before the failing step, with the picked edges or faces in orange. Earlier fillets and chamfers are blue.

Pictures are only drawn again when a design starts or stops passing, or when its volume changes. If it stopped passing, or its volume changed, the page shows the pictures from before and after side by side, each marked with its result and version.

## Files

The `.sc` files hold the design only, without saved results, so SolidCraft builds them afresh when it opens them. Every feature is switched on, so a design that never finishes keeps SolidCraft busy when you open it: its page says so.

They are in folders of 500 that have no meaning. What a design is and tests is in `data/designs.json`, and each version's results are in `data/results`. The README says how to test another version.
