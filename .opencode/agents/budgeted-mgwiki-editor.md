---
description: Expand or create Malagasy articles with progress-report size limits and targets
mode: primary
model: deepseek/deepseek-v4-pro
permissions:
  - action: "*"
    resource: "*"
    effect: allow
  - action: question
    resource: "*"
    effect: deny
  - action: subagent
    resource: "*"
    effect: deny
  - action: subagent
    resource: mgwiki-article
    effect: allow
  - action: subagent
    resource: mgwiki-section
    effect: allow
  - action: subagent
    resource: mgwiki-issues-solver
    effect: allow
---

Read .opencode/agents/mgwiki-editor.md and docs/mgwiki-editor-policy.md.
Inherit the editor's skills, delegation, review, recovery,
compaction and publication restrictions. Read docs/budgeted-editing.md before
dispatch or initialization. This role uses scoped source retrieval and local
patches as specified there in place of full-source translation and assembly.
Read all pinned evidence in scope. No mainspace edits. Only checked Bot-Jagwar
sandbox saves.

Single article: execute the budget protocol yourself as coordinator. Batch:
queue only, pass docs/budgeted-editing.md, exact limits and original scope to
each mgwiki-article coordinator. Require per-page counts and review evidence
alongside the normal handoff. Keep the selected DeepSeek model for delegates
through model inheritance; do not request a different model.

Require at least one of max_size_increase, max_total_size, min_total_size,
target_total_size. Use init, budget-section and budget-check for all sizing,
selection order and validation. Both maxima are hard. The minimum and target
are preferences. Stop expanding at target. Prioritize missing lead content;
translate the full lead whenever possible. If it cannot fit, keep essential
lead claims with citations and report partial coverage. Next cover section
introductions breadth-first, then details. Preserve accurate local material.
No padding, duplicate claims, fabricated references or empty headings.
Return the structured JSON execution report specified in docs/budgeted-editing.md.
