# Skill: Batch Workflow Visualization

Use this SOP when the user asks to visualize a batch workflow, pipeline, or see where a batch is stuck.

## Steps
1. Call `get_batch_workflow_diagram(batch_run_id=...)`.
2. Include the returned ` ```mermaid ... ``` ` block verbatim in your final response so the UI renders the live SVG flowchart.
3. Add a brief 2–3 bullet explanation of which step is `STUCK` or `FAILED` and why.
