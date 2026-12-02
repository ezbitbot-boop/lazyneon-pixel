---
description: Check a local PNG against a pixel-art spec and return its fix list
argument-hint: <image> [--spec spec.json] [validation flags]
---

Run the local `lnpx validate` command with the supplied image and validation options as individual arguments. Return the JSON verdict and suggested fixes. A failed gate has exit code 1. Apply changes only if requested.
