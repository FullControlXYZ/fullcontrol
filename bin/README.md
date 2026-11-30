# bin/ — validation tools

These tools support the Mesh Studio P2S physical-validation milestone (see the validation plan).

These tools call the job builder directly so they can inspect an artifact without going through
the HTTP API. The same P2S job is also available from the API by setting
`printerProfileId` to `bambu_p2s_0.4_pla_textured-pei` (the UI's printer picker); `null`
keeps the generic debug export.

## bin/p2s_export_inspect.py

Assembles the P2S job for a Mesh Studio project document and writes the artifact to a file,
then prints a summary report: pinned-fixture integrity (byte-for-byte vs MANIFEST.json),
start/end block lengths, body stats (point count, extrusion length, E-range, max/mean
segment length, max Z regression within a turn, Z span, design centroid).

```
python bin/p2s_export_inspect.py <project.json> [--out <job.gcode>] [--json]
```

Exit codes: 0 = assembled; 1 = blocked by validation/builder errors; 2 = bad usage.

## bin/p2s_reference_diff.py

Compares our assembled P2S job against a Bambu Studio reference export (Phase P1.3 — see the
validation plan; the reference file is produced by a human slice in Bambu Studio and is not
committed to this repo): line-by-line diff plus a normalized diff that ignores coordinates
and reports only commands/parameters that differ (temps, `M402 K`, `M204` accelerations, fan
commands, prime/purge moves, bed placement moves), plus body-level deltas (purge/prime
presence, placement, move counts).

```
python bin/p2s_reference_diff.py --reference <bambu_studio_reference.gcode> \
    (--project <project.json> | --our-gcode <job.gcode>)
```

Exit codes: 0 = clean template match; 1 = template mismatch; 2 = usage/file error.
