---
name: pixel-art
description: Draw, convert, repair and validate native-resolution pixel icons, portraits, animation sheets, tiles, backgrounds and UI.
license: MIT
---

# Working at the native grid

Record the requested frame size, palette or colour budget, transparency, frame order and output format. For a tile, record the wrapping axes. For animation, record the ground line and duration. Read the pixel-routing skill when choosing a model. The local CLI operates on files.

## Draw a readable silhouette

- For an icon, block out the subject in one flat colour at 1×. Leave a transparent margin. The object should still read when highlights and interior details are hidden.
- For a face, use grouped shadows to locate the brow, nose and jaw. Place a few high-contrast marks at the focal point. Enlarge the preview by an integer when reviewing individual pixels.
- Choose one light direction. Put the largest shadows on planes facing away from it. A concentric dark border around every shape makes a flat object look inflated. Break the outline on lit edges when the neighbouring background supplies enough contrast.
- Group colours into connected clusters. Use a darker, cooler shadow and a lighter, warmer highlight when they fit the material. Use `lnpx palette ramp` as a starting point. Inspect value separation at native size with `palette lint`.
- Follow the staircase of a curve. Change run lengths gradually. Parallel runs of highlight and outline can form distracting bands. Keep deliberate hair strands, glints and one-pixel counters during cleanup. Add hand-placed intermediate colours only within the colour budget. Keep exposed sprite alpha binary.

## Convert a photo or generated pixel image

For photos, use `downscale --size WxH --method kcentroid` to select representative local colours, then quantize the entire asset onto the shared palette. Use `validate --kind photo --input SOURCE --size WxH` to measure structure and colour against the source. Review the face or focal object at 1× before adding details.

For an enlarged pixel image, inspect `grid`, then run `degrid` to a new PNG. It estimates cell period and phase along each axis and samples the interiors. If the image has few edges, inconsistent cell sizes or a known target canvas, use an explicit size. Compare the silhouette before and after recovery.

Use Bayer dithering for a stable ordered texture or Floyd–Steinberg for gradients. Flat areas and small moving subjects usually read better with no dither. Quantize all frames together to keep temporal texture consistent.

## Motion, tiles and UI

- Build a walk from contact, down, passing and up poses. Pin the planted foot to one baseline. Preserve the volume of the torso. Review the last-to-first transition as well as the middle poses. Check the sheet with `validate --kind sprite`, then play a labelled preview at the intended speed.
- Split or join sheets in row-major order. Keep blank timing cells with `sheet split --keep-empty`. Export metadata against the native PNG, keeping duration in milliseconds. Validate the JSON alongside its texture.
- For a repeating tile, move the seam to the centre using `tile offset`, paint across it, then reverse the offset. Inspect a 3×3 preview for repeated landmarks. For a scrolling backdrop, test horizontal wrap if vertical wrap is unnecessary.
- For isometric ground, maintain a consistent two-across, one-down stair rhythm. Match elevations at neighbouring tile edges. For a game kit, compose a small scene with the character, terrain and props to check scale and palette in context.
- Give small UI glyphs consistent stroke width and integer origins. Run `contrast` on each actual foreground/background pair. At 1×, inspect counters and whether icons with different functions also differ in silhouette.

## Check and deliver

Run `validate` with the asset contract. Apply a specific repair from the JSON fix list, save separately and validate the result. `cleanup --overlay marks.png` locates possible stroke defects. Inspect marked pixels before applying `--fix`. Keep an editable native image and deliver scaled previews as separate files. Report the native size, frame count, palette, gate verdict and any remaining visual judgment.
