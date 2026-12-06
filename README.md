# Graintrace

Graintrace is a local browser workbench for reproducing a color study from archived ceramic test tiles. It uses authored, synthetic color readings and arbitrary setting coordinates. Step A, band B and layer names have no chemical or equipment meaning.

## Run

Use Python 3.10 or newer and a modern browser. There are no external packages.

```sh
python3 -m graintrace --demo
```

Open http://127.0.0.1:8000. **Compare history** uses the current target, layer order and optional reference zone. Pick the Band 2, Step 3–5 interval in the initial example and preview a six-slot tray. Enter a ticket code and issue it. In **Round tickets**, fill in the three color components for every issued slot. Saving creates a result batch that participates in the next comparison. **Archive** also accepts single readings in manually opened batches.

The demo loads into an archive with no batches. Omit `--demo` for a blank archive. The default database is `var/graintrace.sqlite3`. Set `--db` for an independent copy or `--port` if 8000 is already in use. The default server listens on loopback for one studio workstation.

## How comparisons work

A tray has nine positions. Each row (A, B or C) is one reference zone. A reference has the expected vector `[60, 0, 0]`. For each tile, the app computes the component-wise mean of reference readings in the same batch and zone, then subtracts the difference between that mean and the expected vector from the raw reading. It uses Euclidean distance in the resulting three-component space (ΔE76). Where local references are missing, evidence stays visible with a raw distance and no corrected distance.

The selected layer is matched in order. Within each fixed B band, adjacent observed A steps at or under the corrected tolerance form a candidate interval. A step qualifies when at least one archived tile qualifies. A tile outside tolerance remains in the evidence table. The tray proposes settings previously observed in that interval and chooses the closest corrected reading to represent each step.

### Two nearby target colors

When two target colors are close, one physical tile can serve both. The **Two-target comparison** evaluates the same corrected reading against each target under its own tolerance. A reading is marked **shared** only when it passes both tolerances; passing just one keeps it exclusive to that target, and a reading missing its local reference never qualifies for either side.

The shared tray leads with one shared interval: each shared tile is a single physical tile hung on both targets (`targets: [0, 1]`). If the tray still has room after the shared run and its references, one exclusive tile per target is added in turn. Issuing and returning reuse the normal ticket flow. The printable worksheet and CSV list, per target, exactly which slots check that color; on return every shared slot is assessed against both targets and each exclusive slot only against its own. Single-target tickets and two-target tickets keep separate indexes.

The tray preview includes one reference in each used zone and places tiles across those zones. A preview becomes an issued ticket only if the current evidence yields the same preview. Its slot map persists. Returning measurements requires the complete set of issued slots and creates a batch in one transaction, with settings taken from the issued ticket.

## Workshop tools

- **Saved studies** preserve the target, search settings and author. Print a summary of the current observations for that study or export the numerical comparison.
- **Setting coverage map** and **Tolerance review** show, respectively, the observed A–B grid and the effect of changing the tolerance for one target. Clicking a cell or distance range reveals the source readings.
- **Inspect batch references** reports the reference spread and the readings that use each reference. **Archive notebook** stores separate observations about archived readings.
- **Import a tray CSV** validates all rows before adding an independent batch. Start with the provided CSV template. The batch inspector also exports original slot coordinates and numerical values.
- **Ticket desk** opens the exact physical arrangement of an issued tray and provides a printable worksheet for initial measurement or the archived return.

## Test

```sh
python3 -m unittest discover -s tests -v
```

The public suite starts the real HTTP server with a temporary SQLite archive. It covers corrected readings, missing controls, candidate continuity, capture, ticket generation, rejected partial returns, and concurrent closeout.
