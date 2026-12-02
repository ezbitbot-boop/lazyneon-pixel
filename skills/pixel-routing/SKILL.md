---
name: pixel-routing
description: Choose the model workflow for a pixel-art task using asset type and explicit budget instructions.
license: MIT
---

# Choose a route

| Asset | Route |
| --- | --- |
| Item, icon, portrait or single drawing | Neon alone. Validate the finished file. |
| Animation, background, seamless tile or photo conversion | Neon draws the draft. Validate it. Carbon uses the draft and fix list to edit or redraw, saves a final file, and validates it. |
| Long game kit | Carbon alone manages the shared palette, tiles, character and composed scene. |

Use `lnpx route TASK` for a JSON recommendation and the underlying case scores. The classifier accepts English and Korean. Give the actual asset type, for example “walk animation” or “초상화”. Round 3 sampled one task per category. The two-stage route gained most on the walk cycle, from 70.5 to 92.0. Portraits keep the single-model route even though a critique workflow won that individual benchmark case.

Exclude critique-only handoffs and Hydrogen from all routes. Consider Fable or Astra only when the user explicitly asks for that particular model. `--quality` expresses a quality preference and grants no spending permission. `--paid fable` or `--paid astra` records that explicit request. Routing produces advice only. If a required stage is unavailable, identify the deliverable as a draft.
