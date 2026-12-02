"""Check row endpoints of an isolated alpha silhouette in canvas coordinates."""


def check(im, mode, footprint):
    alpha = im.getchannel("A")
    box = alpha.getbbox()
    width = box[2] - box[0] if box else 0
    height = box[3] - box[1] if box else 0
    size_ok = width == 2 * height and height >= 2 and (footprint is None or (width, height) == footprint)
    steps = []
    if box:
        rows = []
        for y in range(box[1], box[3]):
            span = alpha.crop((box[0], y, box[2], y + 1)).getbbox()
            rows.append((box[0] + span[0], box[0] + span[2] - 1) if span else None)
        line_dx = 2 if rows[-1][0] >= rows[0][0] else -2
        for i, row in enumerate(rows):
            y = box[1] + i
            if row is None:
                steps.append({"at": [box[0], y], "issue": "empty row"})
                continue
            left, right = row
            if mode == "line" and right - left + 1 != 2:
                steps.append({"at": [left, y], "run": right - left + 1, "expected_run": 2})
            if i == 0 or rows[i - 1] is None:
                continue
            if mode == "line":
                expected = (line_dx, line_dx)
            else:
                # Equal middle rows on even-height diamonds, one apex row on odd heights.
                growth = min(i, height - 1 - i) - min(i - 1, height - i)
                expected = (-2 * growth, 2 * growth)
            for edge, x, prev, want in zip(("left", "right"), row, rows[i - 1], expected):
                if x - prev != want:
                    steps.append({"at": [x, y], "edge": edge, "dx": x - prev, "expected_dx": want})
    return {"mode": mode, "bbox": box, "size": [width, height], "expected_size": footprint,
            "size_ok": size_ok, "off_ratio_steps": steps, "pass": size_ok and not steps}
