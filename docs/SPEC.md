# Spec — to be completed in the first session

Fill this in with Claude before writing code. Prompt to use:

> I want to build volleystats (see CLAUDE.md). Interview me in detail using the AskUserQuestion tool
> about recording setup, hardware, data, scope, edge cases and trade-offs. Skip obvious questions and
> dig into the hard parts. When we have covered everything, rewrite this file as the complete spec
> and adjust docs/PLAN.md milestones if needed.

## Sections the final spec must have
1. Goal and non-goals (phase 1 = setter only)
2. Input: camera position, resolution, fps, venues, lighting
3. Output: CSV schema compatible with the mobile app + review workflow
4. Hardware and runtime budget (minutes of processing per match)
5. Data: how many matches, labelling process, splits
6. Success metrics (link to eval-protocol)
7. Risks and open questions
