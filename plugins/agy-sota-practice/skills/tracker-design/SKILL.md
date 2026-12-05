---
name: tracker-design
description: Use when designing or critiquing an evidence tracker, status register, or work inventory with linked sources, next actions, filters, and responsive keyboard navigation.
metadata:
  author: Native Agent Stack
  tags: "tracker, evidence, design, accessibility"
---

# Design an evidence tracker

## Purpose

Use for an interface where people need to see what needs action and check why a status is justified. For a plain list, arithmetic, or a request to update records without designing the interface, use the task's ordinary workflow.

## Prerequisites

Use a browser to verify rendering and keyboard behavior. When asked to critique a screenshot only, limit findings to visible evidence and mark browser-dependent checks as not tested.

## Instructions

1. Identify the primary reading task, such as finding the next item needing attention or verifying the basis for a status. Ask for missing workflow or evidence when it would change the design. Use neutral sample data for demonstrations.
2. Model each entry with a stable label, status in words, reason, source reference, and next action. Include a source date if known. Distinguish a claimed status from what its source establishes. Show unknown dates and missing evidence explicitly. Report the snapshot date separately from the dates on the sources.
3. Put the most useful control and result count above the register. Keep the heading, filters and feedback in the normal reading flow. Use a real table for comparing records across fields, with a caption, meaningful column headers and an item row header. Link each source with a descriptive label. Use `scope` for simple headers and explicit associations for complex cases. See [WAI Tables](https://www.w3.org/WAI/tutorials/tables/).
4. Distinguish no records, no filter matches, and a load error. For no matches, name the active filter and offer a clear action. Announce result changes without moving focus on each update. Clearing should restore the unfiltered register in one action and leave focus somewhere useful.
5. Keep text and controls within the viewport at 320 CSS px. If the table needs its two-dimensional alignment, put it in its own labeled, keyboard-reachable scroll region. Preserve access to all columns and links. Do not hide document overflow to mask a layout bug. The table exception does not extend to the rest of the page or to individual cells that can wrap. See [WCAG Reflow](https://www.w3.org/WAI/WCAG22/Understanding/reflow.html).
6. Open the result in a browser at narrow (320 CSS px), intermediate, and wide widths. Compare document width with viewport width and table-region scroll width with its visible width. Use Tab and Shift+Tab, activate a filter and clear it with the keyboard, scroll the region with arrow keys when it overflows, and open a source link. Check visible focus on each stop. Log actual results, including skipped checks. Viewport tests alone do not establish full accessibility conformance.

## Critique rubric

For each material finding, cite an observed element and state or viewport, explain the cost to the reader, prescribe one fix, and say how to verify it. Mark checks **Pass**, **Fail**, or **Not tested**. A screenshot can support a visual finding, but cannot prove semantics, keyboard operation, or link validity.

| Check | What makes it pass | Concrete failure and correction |
| --- | --- | --- |
| Reading order and hierarchy | A reader can find the next action, filter and result count before having to decode secondary information. | Equal-weight totals obscure the work. Move the register and actionable field ahead of totals and retest the task of finding a blocked entry. |
| Legibility | Labels and evidence can be read at each width. Row and column boundaries are clear. Long content wraps without clipping. Focus and text remain distinguishable against their surfaces. | A small, faint source label competes with a large badge. Raise source contrast and size, then inspect dense and narrow states. |
| Evidence for status | Text names the status. Opening the source lets the reader confirm the reason and date, or see that proof is missing. | A green dot links to a queue note. Label the status as unverified if completion was never recorded, name the note, and say what would verify completion. |
| Interaction and reflow | Zero matches are explained and reversible. The document stays within the viewport and the table alone scrolls when needed. Keyboard users can act and see their focus. | At 320 CSS px the heading scrolls sideways with the table. Constrain the scrolling wrapper and retest widths plus Tab and ArrowRight. |

Lead a critique with the failure most likely to produce a wrong decision or block the primary task. Keep decorative feedback out unless it affects reading or interaction.

## Examples

Open [the neutral HTML example](assets/tracker.html) as a local file. It uses system fonts and local evidence fragments. Filter by **Deferred** to see no matches and select **Clear filter** to reset. At narrow width, Tab to the register and use the arrow keys to see the remaining columns.

### Downstream overlay

Keep this skill as the shared source. In the downstream project, supply records (item, status key, reason, source label and URL or fragment, next action), a mapping from status keys to visible terms, and CSS custom property overrides. Keep downstream data and vocabulary out of the shared example. Map filters and visible labels from the same status keys.

Put overrides after the default theme in the downstream stylesheet. If the surrounding page has its own theme, use the tracker root as the override scope.

```css
.local-tracker {
  --tracker-surface: #fffdf5;
  --tracker-link: #274677;
  --tracker-focus: #722300;
}
```

Keep the rubric, table semantics, evidence requirements, announcement behavior, and visible focus shared. Repeat contrast, reflow, keyboard, and source checks with the actual downstream values. The [eval cases](evals/evals.json) cover evidence structure, filtering, narrow layouts and critique.
