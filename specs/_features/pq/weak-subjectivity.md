# PQ -- Weak Subjectivity Guide

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Weak Subjectivity Period](#weak-subjectivity-period)
  - [Calculating the Weak Subjectivity Period](#calculating-the-weak-subjectivity-period)
    - [Modified `compute_weak_subjectivity_period`](#modified-compute_weak_subjectivity_period)

<!-- mdformat-toc end -->

## Weak Subjectivity Period

### Calculating the Weak Subjectivity Period

#### Modified `compute_weak_subjectivity_period`

*Note*: Entry into the core counts at weight 1, as consolidation churn does: an
entrant joins the attesting set, and the validator it replaces leaves it while
it stays slashable. Exit churn counts at weight 1, not 2/3: an exit also frees a
core seat, which a new validator fills, funded by the effective balance that
left, as an activation that weighs 1/3. After an inactivity leak, at most
`MAX_EFFECTIVE_BALANCE_PQ` that left the core during it enters at once, see
`update_core`. The total is the stake of the core, whose votes justify. The
orbit is drawn anew each epoch, but it takes no part in justification, so its
turnover needs no term. The churn limits count the attesting set, so they are
slightly larger than limits on the core alone would be, which only shortens the
period.

```python
def compute_weak_subjectivity_period(state: BeaconState) -> Epoch:
    """
    Returns the weak subjectivity period for the current ``state``.
    This computation takes into account the effect of:
        - exit churn (weighted 1)
        - activation churn (weighted 1/3)
        - consolidation churn (weighted 1)
        - core entry churn (weighted 1)
    """
    # [Modified in PQ]
    t = get_total_core_balance(state)
    delta = (
        # [Modified in PQ]
        # An exit also frees a core seat, which its effective balance refills
        get_exit_churn_limit(state)
        + get_activation_churn_limit(state) // 3
        + get_consolidation_churn_limit(state)
        # [New in PQ]
        + get_core_entry_churn_limit(state)
    )
    epochs_for_validator_set_churn = Epoch(SAFETY_DECAY * t // (2 * delta * 100))
    return MIN_VALIDATOR_WITHDRAWABILITY_DELAY + epochs_for_validator_set_churn
```
