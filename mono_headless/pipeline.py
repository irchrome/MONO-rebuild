"""Pipeline call order for the MONO headless core.

This module holds only documentation of the processing order; the functions
live in ``mono_headless.core``. The order is recovered from the master-pipeline
docstring of the original module (recovered changelog) and spec.md §4:

    decode (load_raw_linear)
      -> orient  (_orient_linear, EXIF 1..8)
      -> downsample to preview (downsample_block, ~max_w=1600)
      -> auto levels (linear 0.5%..99.5% percentile stretch, in process_linear)
      -> gamma  (build_gamma_lut, default 2.222)
      -> single-frame HDR (apply_hdr)        [gamma domain, BEFORE denoise]
      -> edge-preserving denoise (edge_preserving_nr)
      -> clarity (apply_clarity)
      -> tone LUT (build_tone_lut: 45% linear + 55% smoothstep(S) + 1.8% fog)
      -> film character (film_curve / film_halation / film_grain / apply_grain)
      -> rotate/flip into proc space
      -> lighting mask (apply_lighting)
      -> sky gradient (top darken, power curve)
      -> vignette
      -> grain (final, profile strength)
      -> dodge/burn signed mask (UI mask, applied here at export time)
      -> spots (apply_spots / _spot_fill_v269)
      -> export (sepia_rgb on JPG path; save_jpg_with_exif / save_tiff_with_exif)

TIFF export is "neutral" (photometry + gamma only, no look tone), so the
film/look chain is skipped for TIFF. JPG takes the full look chain.

Stages not yet implemented raise NotImplementedError in core.process_linear;
this order is the contract they must follow.
"""

PIPELINE_ORDER = [
    "load_raw_linear",
    "_orient_linear",
    "downsample_block",
    "auto_levels",            # implemented inside process_linear
    "build_gamma_lut",
    "apply_hdr",              # gamma domain, before denoise (spec §4)
    "edge_preserving_nr",
    "apply_clarity",
    "build_tone_lut",
    "film_curve",
    "film_halation",
    "film_grain",             # or apply_grain (double layer)
    "_orient_linear",         # proc-space rotate/flip
    "apply_lighting",
    "sky_gradient",           # in process_linear
    "vignette",               # in process_linear
    "apply_grain",
    "dodge_burn_mask",        # in process_linear
    "apply_spots",            # / _spot_fill_v269
    "sepia_rgb",              # JPG only
    "save_jpg_with_exif",     # / save_tiff_with_exif (neutral)
]
