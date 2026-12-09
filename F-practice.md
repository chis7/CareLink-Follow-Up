# First 90 days

In days 1–30, I would map the release path and defect causes with QA, programme staff, and clinic-facing support; join a facility observation; review the highest-risk services; and agree a small shared standard for formatting, errors, authorization, and tests. I would stop direct production edits by pairing on a safer release path and giving the two engineers a supported route to contribute fixes. I would not freeze delivery: use small, reversible changes and keep urgent fixes moving through review.

In days 31–60, I would lead a pilot of CI checks and a reliable smoke-test suite around patient lookup, visit save, and sync. I would help rank the 300-item backlog by patient/service impact, risk, and effort with the BA and programme leads, then make technical debt visible as work tied to delivery risk. Engineers review small pull requests; seniors rotate reviewer duty, and juniors get timely pairing and specific feedback. I would publish current API contracts from the code and agree who owns updates.

In days 61–90, I would measure escaped defects, rollback time, lead time, and test reliability, then expand the practices that helped. I would mentor through design discussions and paired fixes, invite programme colleagues to demos, and raise risks early with options rather than blame.

The two changes I would push first are:
(1) no unreviewed production edits, with a fast reviewed hotfix route, because an audit trail and rollback protect continuity.
(2) a small dependable CI gate for critical patient workflows, because flaky broad coverage gives no safety signal and weekly regressions damage clinic trust.
