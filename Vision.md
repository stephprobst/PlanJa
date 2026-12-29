# PlanJa — A live map of project dependencies

I use PlanJa during planning sessions to see how the main deliverables of
a multi-year project fit together. GitHub Projects is where my team tracks
individual tasks. PlanJa helps me decide what to discuss and what to do next.

## Questions the map helps me answer

- Which deliverables are complete? Which still need attention?
- What does the next milestone depend on?
- If an approval slips, which deliverables could it delay?
- Where do teams depend on each other?

## Edit the plan once

I edit a local text file in VS Code and keep the interactive map open beside it.
I get suggestions for field names, allowed values and existing deliverables.
I can leave comments for other editors and use Markdown in descriptions.

Each deliverable has a unique ID, a title and a description. I list its
direct prerequisites once. PlanJa draws an arrow from each prerequisite
to the deliverable that needs it. I can follow the arrows in either direction.

When I save, the map updates without losing my place. If I make a mistake,
I can see what to fix while the last valid map stays on screen.
I can refer to a deliverable before I define it. A placeholder shows the gap.

## Choose what matters

I decide which fields, statuses and badges make sense for my project.
For example, I can put an owner and an amber “External review” badge on a
card and keep the review notes and issue link in the details drawer.
Status labels make the map readable without relying on colour alone.

I can see progress by looking at the cards or filtering out completed work.
I decide whether work can start. The map shows the relationships I record,
including circular dependencies, without assigning a schedule or changing a status.

## Explore the map in a meeting

I hover over a card to see its direct prerequisites and the deliverables
that depend on it. Clicking opens a side drawer without resizing the cards.
I can search by name, filter by team or badge, and dim or hide unrelated work.

I can arrange cards from left to right, drag them into place and lock the
layout before sharing my screen. New cards leave existing positions intact.
PlanJa saves positions separately so moving a card leaves the plan untouched.

If a review is delayed, I can find its card, see which releases depend on it,
and open the review notes while the team discusses alternatives.
I can export the map for colleagues and review changes to the plan in Git.

## Keep it personal and portable

PlanJa runs locally and works offline after installation. I can open my files
without an account or a shared service. The plan stays readable without PlanJa.
The interface should be quiet enough for a meeting and clear enough to use
across a project with up to 200 deliverables.
