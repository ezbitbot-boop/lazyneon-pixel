# CLI notes

Run `lnpx COMMAND --help` for arguments or `lnpx tools` for JSON command templates. Paths are relative to the working directory. Atlas image references are relative to their metadata file. An explicit output path can replace an existing file.

## Gates

A validation spec is a JSON object. CLI flags override its fields. This example describes four 32×32 walking frames in a single row.

```json
{"kind":"sprite","size":[32,32],"frames":4,"cols":4,"colors":16,"transparent":"require","anim":"walk"}
```

- `canvas_size` uses the per-frame dimensions and sheet layout. With a declared size, a clean integer enlargement fails strict validation and can pass the lenient result. `--allow-upscale` accepts that enlargement. Blended enlargements fail both.
- `color_limit` counts fully opaque RGB colours. Default palette adherence requires at least 99% exact opaque pixels and maximum CIE76 distance of 5. Use `--palette-exact` for strict palette membership. Required transparency checks per-frame borders and rejects fractional alpha.
- Sprite checks cover the occupied area, unique poses, successive silhouette IoU, palette overlap, and bounding-box drift. Repeat `--related OTHER.png` to compare first poses of related native sheets at the same frame size. For photos, supply `--input` to check blurred luminance SSIM, luminance correlation and 8×8 colour error.
- `--style` adds advisory counts. `cleanup` returns coordinates for isolated pixels, L-shaped doubles and irregular stair runs. Its overlay marks orphans magenta, specks red, doubles cyan and jaggies yellow. The default fix binarizes alpha, merges near colours and removes specks and removable doubles. Review jaggies manually. `--orphans` also replaces isolated accents.
- Use `--minimum 4.5` for small text or `--minimum 3` for large text. A contrast report compares two opaque sRGB hex values or all unordered pairs in `--palette`. A palette-wide failure identifies which pairs to avoid for the intended text/background pairing.

## Native grids and palettes

`grid` reports estimated cell size, offset and confidence on both axes. `degrid` resamples estimated cell interiors, with optional palette snapping. Mixed grid spacings, noisy artwork and sparse edges make the native size ambiguous. With a known target, `downscale --size WxH` gives a reproducible canvas.

`palette list` enumerates bundled records. `show` converts palettes and `extract` reads image colours. Supported exchange files include HEX, GPL, JASC PAL, paint.net TXT, JSON, PNG swatches and Aseprite ASE/ASEPRITE. Aseprite import reads first-frame palette entries, ignores fully transparent entries and skips cels. Export writes a one-row RGBA swatch sprite. `palette ramp '#997348' --steps 5 --hue-step 20` makes a shadow-to-light OKLCH ramp. Use a negative angle to reverse the hue direction. `palette lint` reports lightness steps, hue movement and the peak chroma index.

`dither --algo` accepts none, checker (50/50), bayer (4×4), bayer2/4/8, floyd (Floyd–Steinberg), atkinson, sierra-lite and jjn. The default for quantization is no dither. `bg remove` uses a border flood fill, `bg binarize` thresholds alpha, and `bg fill` puts the binary sprite on a solid colour.

## Frames and tiles

Sheet exports use untrimmed, unrotated rectangular cells in row-major order. Specify `--margin` and `--spacing` for gutters, `--frames` for a partially filled last row, and `--layout hash|array` for the frame representation. Aseprite exports support a whole-sequence tag and a uniform duration in milliseconds. TexturePacker exports include a centred pivot. Validation checks texture dimensions, integer rectangle bounds, overlap, source and trim geometry, names, Aseprite durations and tag ranges. As in TexturePacker JSON, a `rotated` frame keeps the unrotated sprite size in `frame.w`/`frame.h` and occupies `h × w` on the texture. Supply `--frame WxH` with the expected gutters to check every rectangle against a fixed grid, and `--frames N` to check the expected count. Pass `--format` to enforce a particular dialect when validating external JSON.

`preview` accepts a list of matching frame images or a sheet with `--frame`. A PNG animation output uses APNG. Choose `--format contact` for a static labelled grid. The sheet commands also offer a filmstrip with `--onion`, and `align --anchor bottom` for foot-line and centre drift. `rotate --angle 30` uses an 8× Scale2x intermediate and nearest sampling.

`tile check` measures wrap colour distance against interior transitions on the chosen axes. For a 3×3 visual check, use `tile preview`. For an autotile sheet, run `lnpx tile template terrain.png --frame 16 --template 47`. The default layout is ascending legal mask ID in row-major order. In a 16-mask set, N, E, S, W are bits 0–3. The 47-mask set adds NE, SE, SW, NW at bits 4–7. A diagonal requires both adjoining cardinal neighbours. For a custom layout, pass `--masks layout.json` containing one ID per cell and null for padding. The checker reports missing, duplicate, illegal or empty slots. Review the artwork at adjoining edges in the target engine.

For a transparent sprite, cleanup also returns the size, bounding box and a representative coordinate of each 4-connected component outside the largest one. Bounding boxes use inclusive pixel coordinates. Supply `cleanup --palette P --overlay marks.png` to locate fully opaque off-palette pixels in blue. Fractional alpha is orange and detached regions have green boxes.
