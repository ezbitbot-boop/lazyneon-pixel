# Changelog

## Unreleased

- Fixed atlas validation of TexturePacker `rotated` frames: `frame.w`/`frame.h` are the unrotated size and the sprite occupies `h × w` on the texture, as pixi.js and Phaser read it. Valid rotated atlases were reported outside the texture, and overlaps with their packed area went unseen.

## 0.1.0

- Added native-grid validation, actionable fix lists and cross-animation pose checks based on the pixel-art benchmark.
- Added edge-preserving downscaling, fractional grid recovery, palette exchange, hue-shifted ramps, quantization, dithering, contrast and pixel cleanup.
- Added nearest and EPX-family scaling, RotSprite-style rotation, sheet alignment, atlas export and validation, animated previews, wrap checks and 16/47 autotile coverage checks.
- Added English and Korean CLI guidance, pixel-art and routing skills, agent tool descriptions and an offline synthetic test suite.
