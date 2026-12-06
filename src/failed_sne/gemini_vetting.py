"""Multimodal stamp & candidate vetting routed through `ModelRouter`.

Uses `ModelRouter` (`configs/pipeline.yaml` -> `model_router`) so each stage automatically
uses the right Gemini model tier without burning high-tier frontier quota on routine steps:
- `tabular_contaminant_screen` -> `batch_triage` (`gemini-3.5-flash-lite`)
- `stamp_vetting`              -> `vet_decision` (`gemini-decision-1`, `v1beta`, 0 output tokens)
- `candidate_dossier`          -> `research_synth` (`gemini-4-hydrogen` w/ ordered fallbacks)
"""

from __future__ import annotations

import base64
import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from failed_sne.config import PipelineConfig
from failed_sne.model_router import ModelRouter

FADER_VETTING_QUESTIONS: dict[str, dict[str, Any]] = {
    "is_saturation_or_subtraction_artifact": {
        "type": "noul",
        "instructions": (
            "Inspect the Rubin Science (left), Template (second), and Difference (third) cutouts "
            "alongside the telemetry JSON. Is the apparent negative flux primarily caused by "
            "detector saturation/bleed/masked core pixels, a positive/negative PSF/astrometric "
            "dipole, bad template sky/glint oversubtraction, or sub-arcsecond neighbor blending "
            "rather than a genuine stellar dimming?"
        ),
    },
    "is_clean_monopolar_point_fade": {
        "type": "noul",
        "instructions": (
            "Does the Difference panel show a clean, round, monopolar negative PSF residual "
            "(blue/negative core without a matching positive red lobe) centered directly inside "
            "the green Gaia DR4 progenitor crosshair, accompanied by a visible brightness drop "
            "from Template to Science?"
        ),
    },
    "physical_or_artifact_class": {
        "type": "choice",
        "instructions": (
            "Classify this Southern-sky negative-flux alert candidate by combining the 3-panel "
            "Rubin stamp morphology, the multi-band light-curve fit, and Gaia DR4 parallax/XP/WISE telemetry."
        ),
        "criteria": {
            "achromatic_failed_sn_candidate": (
                "Clean monopolar negative point-source residual on a luminous evolved progenitor "
                "with a flat-bottomed achromatic flux drop and no RCB/eclipse/saturation flags."
            ),
            "dust_obscured_rcb_or_mass_loss": (
                "Genuine clean stellar dimming showing chromatic optical reddening (Delta BIC favoring "
                "CCM89 dust), carbon-star C2/CN XP bands, R CrB classification, or WISE mid-IR dust shell."
            ),
            "eclipsing_or_pulsating_variable": (
                "Genuine clean stellar dimming caused by an eclipsing binary ingress/minimum, "
                "rebrightening floor, or long-period Mira/AGB pulsation."
            ),
            "saturated_or_bad_template_artifact": (
                "Bright saturated core, masked central pixels, bleed trail, or corrupted reference "
                "template flux causing spurious negative difference photometry."
            ),
            "dipole_or_crowded_blend_artifact": (
                "Bipolar positive/negative PSF misregistration dipole or crowded sub-arcsecond "
                "Gaia/SIF neighbor blend corrupting forced PSF photometry."
            ),
        },
    },
    "failed_sn_followup_priority": {
        "type": "score",
        "instructions": (
            "Score the scientific priority of triggering optical/JWST mid-IR follow-up on this "
            "target specifically as a Failed Core-Collapse Supernova (direct black hole collapse) candidate."
        ),
        "criteria": [
            "Reject: saturation, bad-template subtraction artifact, dipole, foreground dwarf, or confirmed eclipsing binary.",
            "Low: genuine stellar variable best explained by known R CrB carbon dust puff or Mira/AGB pulsation.",
            "Medium: clean monopolar fade of a distant giant/supergiant with partial dust/eclipse ambiguity or limited post-fade baseline.",
            "High: clean monopolar disappearance of a luminous supergiant with flat post-drop floor, achromatic multi-band behavior, and clean Gaia DR4 vetting.",
        ],
    },
}


@dataclass
class GeminiVettingOutput:
    dia_object_id: str
    mode: str
    p_artifact: float
    conf_artifact: float
    p_clean_monopolar_fade: float
    conf_clean_monopolar_fade: float
    predicted_class: str
    class_probabilities: dict[str, float]
    conf_class: float
    followup_priority_score: float
    conf_priority: float
    final_disposition: str
    hydrogen_scientific_note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class GeminiFaderVetter:
    """Executes calibrated `vet_decision` stamp triage and `research_synth` candidate notes via `ModelRouter`."""

    def __init__(
        self,
        cfg: PipelineConfig,
        *,
        router: ModelRouter | None = None,
        dry_run: bool | None = None,
    ) -> None:
        self.cfg = cfg
        self.router = router or ModelRouter.from_config(cfg.model_router, dry_run=dry_run)
        self.dry_run = self.router.dry_run

    def screen_tabular_note(self, summary_payload: dict[str, Any]) -> str:
        """Fast low-cost tabular screening routed to `tabular_contaminant_screen` (`batch_triage`)."""
        prompt = (
            "In one short sentence, flag any obvious variable-star, parallax-foreground, or dipole "
            f"contaminant in this tabular alert summary:\n{json.dumps(summary_payload, sort_keys=True)}"
        )
        txt, _ = self.router.run_stage_text("tabular_contaminant_screen", prompt)
        return txt

    def generate_hydrogen_note(
        self,
        card_png_path: Path,
        telemetry: dict[str, Any],
        pred_cls: str,
        p_art: float,
        p_clean: float,
        prio_score: float,
    ) -> str:
        """Synthesize a 3-sentence candidate dossier routed through `candidate_dossier` (`research_synth`)."""
        if self.dry_run:
            return "Dry-run heuristic assessment."
        b64_png = base64.b64encode(card_png_path.read_bytes()).decode("ascii")
        synth_prompt = (
            "You are an observational time-domain astronomer vetting a Southern-sky 'disappearing star' "
            "(failed core-collapse supernova vs. dust obscuration vs. subtraction artifact) candidate "
            "from Gaia DR4 x Vera C. Rubin LSST alerts. In 3 concise sentences, explain: "
            "(1) what the Science, Template, and Difference stamps show at the green Gaia DR4 crosshair "
            "(noting any saturation, dipole, or SIF neighbor blend), "
            "(2) whether the multi-band light curve and Gaia DR4 parallax/XP/WISE data favor achromatic "
            "disappearance, chromatic dust obscuration (e.g. R CrB / mass-loss), variable star, or artifact, and "
            "(3) the concrete verdict.\n"
            f"Telemetry JSON: {json.dumps(telemetry, sort_keys=True)}\n"
            f"gemini-decision-1 classification: {pred_cls} (p_artifact={p_art}, p_clean_fade={p_clean}, priority={prio_score})."
        )
        primary_model = self.router.spec_for_stage("candidate_dossier").model
        txt, model_used = self.router.run_stage_text(
            "candidate_dossier",
            [
                {"type": "text", "text": synth_prompt},
                {"type": "image", "data": b64_png, "mime_type": "image/png"},
            ],
        )
        if txt.startswith("[Note unavailable:"):
            return txt
        return f"[{model_used}] {txt}" if model_used != primary_model else txt

    @staticmethod
    def _derive_disposition(
        p_art: float,
        p_clean: float,
        pred_class: str,
        astro_flag: str,
    ) -> str:
        if p_art >= 0.60 or pred_class in {"saturated_or_bad_template_artifact", "dipole_or_crowded_blend_artifact"}:
            return "REJECT_SUBTRACTION_OR_SATURATION_ARTIFACT"
        if astro_flag == "REJECT_RCB_CARBON" or pred_class == "dust_obscured_rcb_or_mass_loss":
            return "CLASSIFY_DUST_ENSHROUDED_STAR"
        if astro_flag in {"REJECT_ECLIPSING", "REJECT_LPV_AGB", "REJECT_FOREGROUND"} or pred_class == "eclipsing_or_pulsating_variable":
            return "REJECT_STELLAR_CONTAMINANT"
        if p_clean >= 0.60 and pred_class == "achromatic_failed_sn_candidate":
            return "CANDIDATE_FAILED_SN_FOLLOWUP"
        return "WATCHLIST_AMBIGUOUS_FADER"

    def vet_candidate(
        self,
        dia_object_id: str,
        card_png_path: Path,
        telemetry: dict[str, Any],
        *,
        run_hydrogen_note: bool = False,
    ) -> GeminiVettingOutput:
        """Route 4-panel stamp triage to `stamp_vetting` (`vet_decision`) and optional dossier to `candidate_dossier`."""
        png_bytes = card_png_path.read_bytes()
        b64_png = base64.b64encode(png_bytes).decode("ascii")
        astro_flag = str(telemetry.get("astrophysical_vetting_flag", ""))

        if self.dry_run:
            is_sat = bool(telemetry.get("is_saturated_or_masked_core")) or float(telemetry.get("frac_sat_center", 0.0)) > 0.2
            is_dip = bool(telemetry.get("is_dipole_or_ringing_suspect"))
            p_art = 0.88 if (is_sat or is_dip) else 0.12
            p_clean = 0.15 if (is_sat or is_dip) else 0.84
            if is_sat:
                pclass = "saturated_or_bad_template_artifact"
            elif is_dip:
                pclass = "dipole_or_crowded_blend_artifact"
            elif astro_flag == "REJECT_RCB_CARBON" or telemetry.get("lc_preferred_mechanism") == "chromatic_dust_obscuration":
                pclass = "dust_obscured_rcb_or_mass_loss"
            elif astro_flag != "PASS_SUPERGIANT":
                pclass = "eclipsing_or_pulsating_variable"
            else:
                pclass = "achromatic_failed_sn_candidate"
            disp = self._derive_disposition(p_art, p_clean, pclass, astro_flag)
            return GeminiVettingOutput(
                dia_object_id=str(dia_object_id),
                mode="dry_run",
                p_artifact=p_art,
                conf_artifact=0.85,
                p_clean_monopolar_fade=p_clean,
                conf_clean_monopolar_fade=0.85,
                predicted_class=pclass,
                class_probabilities={pclass: 0.8},
                conf_class=0.85,
                followup_priority_score=0.2 if p_art > 0.5 else 1.8,
                conf_priority=0.85,
                final_disposition=disp,
                hydrogen_scientific_note="Dry-run heuristic assessment.",
            )

        context_prompt = (
            "Rubin LSST 4-panel fader vetting card: Science visit cutout (panel 1), Template reference "
            "cutout (panel 2), Difference = Science - Template cutout (panel 3; green open crosshair = "
            "Gaia DR4 progenitor, orange diamond = Gaia DR4 SIF crowded-field neighbor, magenta circle = "
            "Gaia DR4 nominal neighbor), and normalized multi-band total-flux light curve (panel 4).\n"
            f"Candidate Telemetry JSON:\n{json.dumps(telemetry, sort_keys=True)}"
        )
        decision_input = [
            {"type": "text", "text": context_prompt},
            {"type": "image", "data": b64_png, "mime_type": "image/png"},
        ]

        res = self.router.decide(decision_input, FADER_VETTING_QUESTIONS, stage="stamp_vetting")
        ans = res.answers
        q_art = ans["is_saturation_or_subtraction_artifact"]
        q_clean = ans["is_clean_monopolar_point_fade"]
        q_cls = ans["physical_or_artifact_class"]
        q_prio = ans["failed_sn_followup_priority"]

        p_art = round(float(q_art.noul), 4)
        c_art = round(float(q_art.confidence), 4)
        p_clean = round(float(q_clean.noul), 4)
        c_clean = round(float(q_clean.confidence), 4)
        pred_cls = str(q_cls.choice)
        probs_cls = {str(k): round(float(v), 4) for k, v in (q_cls.probabilities or {}).items()}
        c_cls = round(float(q_cls.confidence), 4)
        prio_score = round(float(q_prio.score), 4)
        c_prio = round(float(q_prio.confidence), 4)

        disp = self._derive_disposition(p_art, p_clean, pred_cls, astro_flag)

        note = ""
        if run_hydrogen_note:
            note = self.generate_hydrogen_note(card_png_path, telemetry, pred_cls, p_art, p_clean, prio_score)

        return GeminiVettingOutput(
            dia_object_id=str(dia_object_id),
            mode="live",
            p_artifact=p_art,
            conf_artifact=c_art,
            p_clean_monopolar_fade=p_clean,
            conf_clean_monopolar_fade=c_clean,
            predicted_class=pred_cls,
            class_probabilities=probs_cls,
            conf_class=c_cls,
            followup_priority_score=prio_score,
            conf_priority=c_prio,
            final_disposition=disp,
            hydrogen_scientific_note=note,
        )
