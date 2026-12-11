# neon-usage

A spacecraft-style console above the Claude Code prompt. Dials show context,
5-hour, weekly and cost usage: green up to 70%, orange above 70%, red from 90%.
Cost is a share of a session budget ($10 unless you set `budgetUsd`).

Buttons for Owl, Vicki, Mouse and Rydia ask that agent to propose a task. Nothing
starts until you press Launch. Each proposal makes one small Haiku model call
that includes the last few messages of the session. Launching needs the
`jt-agents` plugin.

Test with `claude plugin test plugins/neon-usage`.

Sessions on one computer share their latest 5-hour and weekly readings, with no
model calls.
