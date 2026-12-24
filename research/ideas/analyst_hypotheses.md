# Analyst pre-registered hypotheses (written BEFORE any evaluate() call)
Budget: max 8 evaluate() calls. Vol target 10%, cap 3x gross. Calendar flags shifted 2 trading days earlier.

H1 Gasoline pre-season build (long RB / short CL, equal-vol-ish via vol_target).
  Reason: refiners shift yield to gasoline ahead of US driving season; RB inventory is built and
  the RB-CL crack tends to firm into spring. Window FIXED from economics: 15 Jan - 30 Apr.
H2 Heating oil pre-winter (long HO / short CL). Reason: distillate stocking ahead of heating season.
  Window FIXED: 15 Aug - 15 Nov. Expected weak; tested only as a second, separate seasonal.
H3 Index-roll pressure (short CL during 5th-9th business day of each month, flat otherwise).
  Reason: GSCI/BCOM-style longs sell the front contract and buy the deferred over the roll window,
  pushing the front down relative to the deferred; a reversal is expected after the window.
  Direction chosen from mechanism, not from results.
H4 Refinery maintenance (long RB/HO vs short CL, Mar-Apr and Sep-Oct turnaround). Overlaps H1;
  only run if H1 is clearly unlikely to pass, to avoid trials spent on near-duplicates.
H5 Expanding-window seasonal (no fixed months): for each calendar month, go long RB-CL crack if the
  average crack return in that month over ALL prior years is positive, using only past data.
  Tests whether the economic seasonal survives an honest, non-chosen estimator.

Trial plan: H1, H2, H3, H5 each once (4 calls). Reserve up to 3 for a single refinement or the final
null run. Any refinement must be declared here with its economic reason before it runs.
