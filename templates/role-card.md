# <role name>

<!--
The role card. Copy this file to plugins/<role>/ROLE.md and fill in every
section. The seven `##` headings are fixed: keep their names and their order,
and add no others. tests/test_roles.py fails a role whose card lacks a heading
or leaves a section empty, and a section that still holds only an
angle-bracket placeholder or a comment counts as empty.

Keep it short. The card is what a person, a team's orchestrating skill, or
another role reads to decide whether to call this role and what to hand it;
the skills and the agent file hold the how.
-->

## Purpose

<One or two sentences: what this role is for, and when to reach for it.>

## Input

<What the caller hands over: the fields, which are required, and what the role
does when an optional one is missing.>

## Returns

<What comes back, and in what form: files written, a report, a verdict.>

## Skills

<One bullet per skill in this plugin's skills/, as `name`: what it does. Every
skill is listed, and nothing is listed that is not there.>

## Tier

<The capability and reasoning effort the role runs at, such as "everyday,
medium effort". Name a capability (bulk, scoped, everyday, frontier), never a
provider's model: the models table maps one to the other.>

## Never does

<The limits a caller can rely on: what this role will not do even when asked.>

## Evals

<Where the role's eval suite is, or that it has none yet.>
