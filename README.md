# LazyNeon Pixel

**한국어** · 네이티브 해상도의 픽셀 아트를 검사하고 고치는 로컬 플러그인입니다. 사진을 도트로 변환하거나, 확대된 그림의 실제 격자를 복원하거나, 스프라이트 시트와 미리보기를 만들 수 있습니다. `lnpx`는 파일을 처리하고 JSON을 반환합니다. 모델 선택은 조언만 제공합니다.

**English** · An offline pixel-art plugin and CLI. Recover a native grid, reduce a photo onto a palette, check a walk cycle, or export a texture and frame metadata. Every processing command writes one JSON object to stdout.

## 설치 · Setup

Use Python 3.10 or newer. From the plugin root, create and activate a virtual environment, install Pillow, and put the launcher on your shell path. The same commands work for development. If Pillow is already installed for your interpreter, use `python3 -m venv --system-site-packages .venv` to reuse it offline.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
export PATH="$PWD/bin:$PATH"
lnpx --version
lnpx tools
python -m unittest discover -s test
```

플러그인 루트는 `plugin.json`이 있는 폴더입니다. 호스트에서 이 폴더를 로컬 플러그인으로 선택하면 사용할 명령은 `/pixel-art`, `/pixel-check`, `/pixel-route`입니다. 셸에서는 같은 작업을 `lnpx`로 실행할 수 있습니다. PATH를 설정하지 않은 경우 루트에서 `.venv/bin/python -m lnpx`를 사용하세요.

The manifest, skills, commands and rules live together at the checkout root. To use the launcher from another directory, invoke it with the activated environment or pass its full path to that environment’s Python.

## 바로 실행 · First run

다음 예제는 외부 그림 없이 5색 램프를 생성하고, 4배로 확대한 뒤 원래 격자로 복원합니다. The output swatch is a five-pixel strip. The last command checks every pixel against the saved palette.

```sh
lnpx palette ramp '#997348' --steps 5 -o out/ramp.hex
lnpx palette show out/ramp.hex -o out/native.png
lnpx upscale out/native.png --scale 4 -o out/large.png
lnpx downscale out/large.png --size 5x1 --method center -o out/restored.png
lnpx validate out/restored.png --size 5x1 --palette out/ramp.hex --palette-exact
```

## 작업 예시 · Asset recipes

| 작업 / Task | Command |
| --- | --- |
| 아이콘 색 수와 투명 배경 검사 / Icon contract | `lnpx validate item.png --kind icon --size 32x32 --colors 16 --transparent require --style` |
| 사진을 48×32 도트로 / Photo conversion | `lnpx downscale source.png --size 48x32 --colors 16 -o pixel.png` |
| 원본 사진과 비교 / Photo fidelity | `lnpx validate pixel.png --kind photo --input source.png --size 48x32 --colors 16` |
| 가짜 도트의 격자 복원 / Restore a generated grid | `lnpx degrid draft.png --palette shared.hex -o native.png` |
| 색상 고정 / Apply a palette | `lnpx palette apply item.png --palette shared.hex -o mapped.png` |
| 색 수 줄이기 / Learn a palette | `lnpx quantize source.png --colors 12 --save-palette shared.hex -o reduced.png` |
| 디더링 / Dithering | `lnpx dither pixel.png --palette gray-4 --algo floyd -o dithered.png` |
| 선 결함 위치 / Inspect stroke defects | `lnpx cleanup native.png --overlay marks.png` |
| 보정본 저장 / Repair a copy | `lnpx cleanup native.png --fix -o clean.png` |
| EPX 확대 / Edge-aware upscale | `lnpx upscale native.png --method epx --scale 2 -o double.png` |
| 타일 반복 검사 / Tile wrap | `lnpx tile check tile.png --axes xy` and `lnpx tile preview tile.png -o wrap.png` |
| UI 문자 대비 / Text contrast | `lnpx contrast '#202030' '#fff1ce' --minimum 4.5` |

걷기 시트의 예에서는 32×32 프레임 4개가 가로로 배열되어 있습니다. Split and join keep row-major order. Use a fixed frame size and select `--keep-empty` when blank cells carry timing information.

```sh
lnpx validate walk.png --kind sprite --size 32 --frames 4 --transparent require
lnpx sheet split walk.png --frame 32 --keep-empty -o frames
lnpx sheet join frames/*.png --cols 4 -o joined.png
lnpx preview joined.png --frame 32 --format gif --fps 10 -o walk.gif
lnpx preview joined.png --frame 32 --format apng --fps 10 -o walk.apng
lnpx preview joined.png --frame 32 --format contact -o contact.png
lnpx sheet export joined.png --frame 32 --format aseprite --tag walk --duration 100 -o walk.json
lnpx sheet export joined.png --frame 32 --format texturepacker --layout array -o atlas.json
lnpx sheet validate atlas.json
```

### 프레임 타이밍 검사 · Frame timing lint

`lnpx sheet timing walk.json --tick-ms 50 --min-ms 50 --max-ms 250`

Aseprite JSON의 프레임별 시작 시각, 지속 시간, 전체 재생 시간을 밀리초로 표시합니다. 예를 들어 150ms 홀드는 50ms 틱 세 번에 해당합니다. 허용 범위나 틱 배수를 벗어나면 해당 프레임에 사유를 기록하고 종료 코드 1을 반환합니다.

Reads hash or array frames in file order. The report covers one forward pass through the records. Durations must be positive whole milliseconds. Bounds are inclusive and optional. Use `--tick-ms` to see the number of ticks in each hold. A missing or invalid duration makes subsequent start times and the total unknown (`null`). The texture is optional for this metadata check.

### 어니언 스킨 연락 시트 · Onion-skin contact sheet

`lnpx preview walk.png --frame 32 --format contact --onion --cols 2 -o poses.png`

각 칸에 이전 자세는 빨강, 다음 자세는 파랑으로 겹쳐 표시합니다. 첫 프레임과 마지막 프레임도 이어서 비교하며, 여러 줄로 배치하려면 `--cols`로 열 수를 지정하세요.

Supply a sheet or equal-sized image files in playback order. Each cell shows the current pose over its neighbours at 35% opacity. Captions count the colours in the original pose. The grid uses a checker background by default; `--bg none` uses the white page beneath the ghosts.

### 체커 디더링 · Checker dithering

`lnpx dither tile.png --palette gray-4 --algo checker -o textured.png`

중간색을 두 팔레트 색의 1픽셀 체커 무늬로 표현합니다. 원래 팔레트에 있는 색은 단색으로 유지합니다. `lnpx quantize`에서도 `--dither checker`를 쓸 수 있습니다.

Checker mode tries a 50/50 mix of the nearest swatch and a second palette colour in the selected colour space. At full strength it uses the pair when its midpoint is closer than the nearest solid swatch. Lower `--strength` from 1 toward 0 to restrict the pattern to closer midpoint matches. Zero uses solid colours throughout.

### 팔레트 색 교체 · Palette swap

`lnpx palette swap item.png --map recolour.json -o variant.png`

`recolour.json`에 원래 색과 바꿀 색을 `{"#193050":"#905020","#905020":"#193050"}`처럼 적습니다. 원본 색을 기준으로 한 번씩 교체하므로 두 색을 맞바꿀 수 있습니다.

Each key and value is a three- or six-digit RGB hex colour. The command replaces exact matches on visible pixels in one pass and preserves alpha, unmapped colours and fully transparent pixels. The JSON result includes the number of pixels whose colour changed.

### 외곽선 · Outline

`lnpx outline sprite.png --selout --palette ramp.hex --diagonal -o edge.png`

기본값은 4방향 1px 검은 외곽선입니다. `--position inner`는 안쪽 경계에 그리며, `--diagonal`은 대각선 이웃도 포함합니다. 바깥 선을 모두 담으려면 투명 여백 1px을 남기세요.

Any nonzero alpha marks the silhouette. The outer stroke is clipped to the canvas. Inner strokes retain the original alpha. Use `--color '#243040'` for a solid stroke or `--selout` for the shadow end of the adjacent fill's five-step ramp. With a palette, selout chooses the darker swatch nearest that shadow, keeping the fill colour if none is darker. At a junction, cardinal neighbours take priority.

### 색각 시뮬레이션 · Colour vision

`lnpx cvd ui.png --mode deutan --threshold 5 -o preview.png`

`lnpx validate ui.png --cvd --cvd-threshold 5`

제1형(protan), 제2형(deutan), 제3형(tritan)을 지원합니다. 변환 후 CIE76 ΔE가 기준보다 작은 원본 색 쌍을 JSON으로 반환합니다. 이미지 없이 `--palette`만 검사할 수도 있습니다. `validate --cvd`는 세 유형을 모두 검사하며, 하나만 검사하려면 유형 이름을 붙이세요.

Simulation applies the full-severity matrix in linear sRGB, clips to the display gamut, and measures CIE76 on the resulting 8-bit colours. The default threshold is 5. A collision returns exit 1 and still writes the requested preview. Both commands check the supplied palette or, by default, all distinct visible image colours. [Machado, Oliveira & Fernandes (2009)](https://doi.org/10.1109/TVCG.2009.113)

### 노멀맵과 조명 · Normals and lighting

`lnpx normalmap sprite.png --height height.png --strength 4 -o normals.png`

기본 높이 입력은 원본 명도입니다. 같은 크기의 높이 이미지나 `--mask`를 지정할 수 있습니다. 마스크에 투명도가 있으면 알파값을, 모두 불투명하면 명도를 사용합니다.

The 3×3 Sobel operator samples alpha-weighted luma and clamps at canvas edges. The normal axes point right, up and toward the viewer. A flat surface encodes as RGB (128, 128, 255). The default snaps azimuth to 45° and tilt to 22.5° increments. Use `--smooth` for continuous slopes. Sprite alpha is preserved.

`lnpx light sprite.png --normal normals.png --direction -1 1 1 --palette ramp.hex -o lit.png`

벡터는 표면에서 광원을 향합니다. 예제는 왼쪽 위 앞쪽에서 비춥니다. 계산한 색을 지정한 팔레트에 맞추며 원본 알파를 유지합니다.

Diffuse intensity is max(0, N·L) for unit vectors. It scales linear RGB before nearest-palette matching in Oklab. The default palette contains the visible sprite colours plus black.

### 아이소메트릭 검사 · Isometric checks

`lnpx iso ground.png --footprint 32x16`

`lnpx iso edge.png --mode line`

투명 여백을 뺀 영역에서 마름모의 가로세로 비율과 양쪽 경계의 계단을 검사합니다. 선 하나를 검사할 때는 배경을 투명하게 두고 `--mode line`을 쓰세요. `off_ratio_steps`의 좌표는 원본 캔버스 기준입니다.

Tile mode measures the outer alpha contour of one ground tile. Each edge moves two pixels per row, with two equally wide middle rows for even heights. Line mode expects a single two-pixel run per row moving left or right at a constant slope. A failed size or step check returns exit 1. The bounding box excludes its right and bottom endpoints.

### 비트맵 글꼴 · Bitmap fonts

```sh
lnpx font export glyphs.png --cell 8x8 --chars 'AB가 ' --proportional -o ui.fnt
lnpx font render ui.fnt --text '가 AB' -o label.png
lnpx font render glyphs.png --cell 8x8 --chars 'AB가 ' --text 'AB' -o mono.png
```

글리프 시트는 투명 배경의 일정한 크기 칸으로 구성합니다. `--chars`에는 왼쪽에서 오른쪽, 위에서 아래 순서로 글자를 적습니다. 공백도 한 칸을 차지합니다. 내보내기는 글리프 사각형, 오프셋, 다음 글자까지의 이동량을 JSON과 .fnt에 기록합니다.

Monospaced rendering preserves cell bearings and advances by the cell width. Proportional mode removes left padding and advances by ink width plus one pixel. A blank glyph advances by half the cell width, rounded down to at least one pixel. Line height and baseline default to the cell height. Keep the sheet at the relative path recorded in the descriptor. Rendering accepts multiline Unicode text, a sheet or a single-page unpacked RGBA text descriptor with no kerning pairs. [BMFont file format](https://www.angelcode.com/products/bmfont/doc/file_format.html)

## 모델 선택 · Model routing

| Asset | Route |
| --- | --- |
| 아이템·아이콘·초상화 / Items, icons, portraits | Neon alone |
| 애니메이션·배경·타일·사진 변환 / Animation, backgrounds, tiles, photo conversion | Neon draft → Carbon edits or redraws and saves the final |
| 장기 게임 키트 / Long game kit | Carbon alone |

`lnpx route '걷기 애니메이션'` returns the route and benchmark context. Exclude Hydrogen and critique-only handoffs. Fable and Astra require an explicit request for that model. 품질 우선 옵션만으로 유료 모델을 선택하지 않습니다.

## 검사 결과 · Results

`0`은 성공, `1`은 검사 실패, `2`는 잘못된 인수 또는 입력 오류입니다. `validate`의 `failed`와 `fixes`에서 실패한 조건과 수정 방법을 확인하세요. 읽을 수 없는 대상 파일도 검사 실패로 보고합니다.

Use exit 0 for success, 1 for a failed check, and 2 for usage or input errors. Help and version output are plain text. For thresholds, template ordering, atlas conventions and machine-readable command discovery, see the [CLI notes](docs/cli.md) and [tool manifest](tools/manifest.json). Code and palette credits are in [LICENSE](LICENSE) and [NOTICE](NOTICE).
