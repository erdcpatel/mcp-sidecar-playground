# Skill: Day-over-Day (DoD) Regression Review

Use this SOP when comparing a `batch_name` across business dates or investigating slowdowns.

## Steps
1. Call `compare_batch_dod(batch_name=...)`.
2. Quantify the total duration delta in seconds and percentage (`duration_delta_sec`, `duration_pct_change`).
3. Highlight `top_bottleneck_step` and show a markdown table of all 6 sub-step deltas (`current_duration_sec` vs `previous_duration_sec`).
4. Check if `failed_trades_delta` changed alongside the latency spike.
