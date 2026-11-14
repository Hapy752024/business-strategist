# Differentiation through customer needs

Load when looking for differentiation white space or choosing a promise. Everything here produces hypotheses until customer behaviour says otherwise. Catalogue rows, behavioural lenses and the test battery are in the differentiation lookup, linked directly by the skills that use it.

## The chain

Unmet need → felt value → mechanism → structural advantage → observable proof. A position fails at its weakest link. Levers such as price or convenience describe what a supplier changes, not why a buyer switches, so rank the need first and look up mechanisms afterwards.

## Enough, not everyone

A venture does not need to serve everyone. It needs enough reachable customers in one target group to meet the founder's required scale, and a position that strongly appeals to that group. Leaving other groups cold is acceptable and often a sign of focus, so breadth earns no credit. A small group works when the numbers work, using the required-customer calculation in `references/strategic-positioning.md`. A large group fails when it cannot be reached or served at a contribution.

## Decision modes

A segment is rarely one need profile. People differ in what they prioritise, such as affordability or control, and in how they want to decide.

| Mode | Wants |
|---|---|
| `self_directed` | To research, compare and decide alone |
| `validator` | To decide after someone knowledgeable confirms it |
| `delegator` | Someone trusted to decide |
| `disengaged` | Not to deal with it |

A mode belongs to a situation, not a personality. Never infer it from demographics or nationality. Control and delegation conflict in one default experience, so serving both needs separate paths that are costed. Desk evidence can show that a mode exists but cannot size it. A menu test or survey can.

## Seven tests

| Test | Question |
|---|---|
| Relevant | Does it serve an important outcome for this group? |
| Visible | Can the buyer understand the difference before buying? |
| Material | Is the improvement large enough to change behaviour? |
| Defensible | Is it hard or unattractive for incumbents to copy? |
| Economic | Can an entrant deliver it at an acceptable margin? |
| Felt now | Can the target group feel the benefit, or the removed pain, at the moment that matters, usually the decision and sometimes just after buying? |
| Enough | Are there enough reachable customers in the target group to meet the required scale? |

## Measuring unmetness

From desk evidence, classify only: `dissatisfied`, `nonconsumer_blocked`, `overserved`, `adequately_served` or `insufficient_evidence`. Never derive an opportunity score from mention counts or invented ratings.

A number needs a rated sample from `build_interview_kit.py --voc-synthesis`, recruited without payment.

- Importance and satisfaction are the share answering very or extremely on a 5-point scale, multiplied by 10.
- Opportunity = importance + max(importance - satisfaction, 0).
- Score each need-based group separately. A whole-sample score can hide a need that is severe for half the market.
- An opportunity value needs at least 30 screened respondents per group and a `sample_ref`. The validator rechecks both.
- 10 or above is a conventional marker of an underserved outcome. It is not willingness to pay.

## Structural advantage

Name why this entrant can deliver and why the incumbent cannot or will not copy.

- Record incumbent conflict as `cannibalise`, `commission_cut`, `system_rebuild`, `none` or `unknown`, with the channel economics or statement behind it.
- "We move faster" is a feature. Automation, data or AI alone establish nothing without an imitation barrier.
- A bank can copy a financing offer quickly. Financing differentiates only when tied to data or underwriting others lack, or when it creates channel conflict for the incumbent.

## Selection

1. Write solution-free outcomes in the buyer's words from reviewed evidence: direction + metric + object + context.
2. Classify unmetness and build the needs matrix (`build_whitespace_matrix.py --voc-synthesis`).
3. Choose one target group by need and decision mode, and name who is excluded.
4. Pick one primary need that is unmet and felt now for that group.
5. Add one reinforcing need that covers the primary mechanism's weakness, for example a guarantee behind financing.
6. Only then choose mechanisms, and name the structural advantage of each.
7. Check the group is large and reachable enough for the required scale.

## Position statement

For [segment] who feel [need, in felt form] when [trigger], we deliver [immediate visible benefit] and [long-term benefit] through [mechanism], unlike [current alternative], because [structural advantage the incumbent will not copy], and we prove it by [guarantee or evidence seen before paying]. Not for [excluded group].
