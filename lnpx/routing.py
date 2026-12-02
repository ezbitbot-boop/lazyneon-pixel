"""Model routing for pixel-art work, from pixelart-bench rounds 2-3 (Gemini app, Task mode, 2026-11-30..12-01).

Case score = 0.5 x blind pairwise win rate (Claude Opus 5.5 + GPT-6.2 Astra judges, both A/B orders)
+ 0.5 x automatic quality (0 if a hard gate failed). One run per case (n = 6); judge kappa = 0.35.
This module only *advises*; it never launches a model.
"""
from __future__ import annotations

import re

# Round-3 case scores. A = Neon draft -> Carbon fixes/redraws and saves; B = Carbon critique -> Neon fixes.
EVIDENCE = {
    "photo": {"case": "q1-harbor-128", "neon": 67.3, "carbon": 57.4, "two_stage": 79.9, "critique": 70.3, "carbon_stage_min": 17.6,
              "best_paid": "Opus 92.1, Fable 90.2; Astra 46.9 (0% blind)"},
    "background": {"case": "q2-forest-bg-256x144", "neon": 75.0, "carbon": 77.8, "two_stage": 90.3, "critique": 69.4, "carbon_stage_min": 10.3,
                   "best_paid": "Fable 90.3, Astra 88.9"},
    "items": {"case": "q3-items-96", "neon": 82.8, "carbon": 78.8, "two_stage": 81.7, "critique": 73.1, "carbon_stage_min": 23.3,
              "best_paid": "Fable 82.7"},
    "portrait": {"case": "q4-portrait-96", "neon": 75.1, "carbon": 79.4, "two_stage": 72.4, "critique": 89.1, "carbon_stage_min": 18.3,
                 "best_paid": "Fable 86.8, Opus 86.5"},
    "animation": {"case": "q5-knight-walk-64", "neon": 70.5, "carbon": 61.4, "two_stage": 92.0, "critique": 56.3, "carbon_stage_min": 19.7,
                  "best_paid": "Astra 80.7, Fable 78.8"},
    "kit": {"case": "q6-gamekit-long", "neon": 73.3, "carbon": 88.4, "two_stage": 79.0, "critique": 67.5, "carbon_stage_min": 25.1,
            "best_paid": "Fable 92.8, Astra 88.7"},
}
OVERALL = {"fable": 86.9, "two_stage": 82.5, "opus": 76.0, "neon": 74.0, "carbon": 73.9, "astra": 71.7, "critique": 71.0,
           "sol_super": 68.2, "sol": 66.4, "hydrogen": 54.4}

PATTERNS = [
    ("kit", r"game ?kit|게임 ?키트|asset ?pack|에셋 ?팩|tileset.*(character|hero|scene)|타일셋.*(캐릭터|주인공|장면)|kit\b|키트"),
    ("animation", r"animat|sprite ?sheet|walk|run cycle|idle|attack|frames?\b|애니|스프라이트 ?시트|걷기|달리기|프레임|모션|공격"),
    ("photo", r"photo|picture|convert|pixelat|from (an )?image|사진|변환|도트로 바꿔|픽셀화|이미지를 도트"),
    ("background", r"background|backdrop|tile|seamless|parallax|tileable|배경|타일|이음매|패럴랙스"),
    ("portrait", r"portrait|초상|얼굴|인물|face|avatar|아바타|headshot"),
    ("items", r"item|icon|weapon|potion|sword|chest|inventory|아이템|아이콘|무기|물약|보물 ?상자|인벤토리"),
]

NEVER = [
    "Carbon critique -> Neon fix (B): 71.0 overall, -3.0 vs Neon alone; Neon broke drawings while applying notes (won only the portrait).",
    "Hydrogen: last in round 3 (54.4, blind 13.9%) and round 2 (56.9).",
    "Paid models (Fable, Astra) without an explicit user request: never auto-spend.",
]
CAVEATS = [
    "One run per case (n = 6); judges agreed on 67% of 540 comparisons (Cohen's kappa = 0.35).",
    "Measured in the Gemini app (Task mode, default thinking), not on the Antigravity host; host tiers are unmeasured.",
    "Opus and Astra were judges and entrants (possible self-family bias).",
    "Two-stage times are serial sums; the Carbon stage adds ~10-25 min per case (mean 19).",
    "Carbon redrew all 6 drafts rather than patching them: give it the draft as reference, not as a constraint.",
]


def classify(task: str) -> str:
    t = task.lower()
    for name, pat in PATTERNS:
        if re.search(pat, t):
            return name
    return "single"


def route(task: str, quality: bool = False, paid_opt_in: str | None = None) -> dict:
    cat = classify(task)
    ev = EVIDENCE.get(cat)
    if cat == "kit":
        steps = ["Carbon (medium) alone: shared palette -> tileset -> character -> composed scene -> lnpx validate"]
        why = "Carbon alone 88.4 vs two-stage 79.0 vs Neon 73.3 (round 3); round 2 Carbon 99.5 vs Neon 87.2."
    elif cat in ("animation", "background", "photo"):
        steps = ["Neon (high) draft", "lnpx validate the draft (gates + fix list)",
                 "Carbon (medium) gets the draft as reference and saves its own fixed/redrawn final file",
                 "lnpx validate the final"]
        why = f"two-stage {ev['two_stage']} vs Neon {ev['neon']} ({ev['two_stage'] - ev['neon']:+.1f}), Carbon alone {ev['carbon']}; Carbon stage {ev['carbon_stage_min']} min."
    else:  # items, portrait, single drawings
        steps = ["Neon (high) alone", "lnpx validate + lnpx cleanup before delivery"]
        if ev:
            why = f"Neon {ev['neon']} vs two-stage {ev['two_stage']} ({ev['two_stage'] - ev['neon']:+.1f}): review adds ~{ev['carbon_stage_min']:.0f} min for no gain."
        else:
            why = "Single drawings follow the items/portrait result: Neon alone, review adds time without gain."
        if quality:
            why += " --quality does not change this: the two-stage route measured lower here."
    res = {"task": task, "category": cat, "route": steps, "why": why, "evidence_round3": ev,
           "overall_round3": OVERALL, "never": NEVER, "caveats": CAVEATS}
    if paid_opt_in:
        if paid_opt_in == "fable":
            res["paid_option"] = ("Fable (user asked): best overall 86.9, but 108.6 min and $45.71 for 6 cases. "
                                  f"This category: {ev['best_paid'] if ev else 'n/a'}.")
        else:
            warn = " Avoid for photo conversion (0% blind, 46.9)." if cat == "photo" else ""
            res["paid_option"] = (f"Astra (user asked): fastest and cheap (7.0 min, $1.58 for 6 cases), 71.7 overall; "
                                  f"strong on walk animation (80.7) and game kit (88.7).{warn}")
    return res
