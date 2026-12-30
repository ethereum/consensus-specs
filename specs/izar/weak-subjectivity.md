# Izar -- Weak Subjectivity Guide

*Note*: This document is a work-in-progress for researchers and implementers.

<!-- mdformat-toc start --slug=github --no-anchors --maxlevel=6 --minlevel=2 -->

- [Weak Subjectivity Period](#weak-subjectivity-period)
  - [Calculating the Weak Subjectivity Period](#calculating-the-weak-subjectivity-period)
    - [Modified `compute_weak_subjectivity_period`](#modified-compute_weak_subjectivity_period)

<!-- mdformat-toc end -->

## Weak Subjectivity Period

### Calculating the Weak Subjectivity Period

#### Modified `compute_weak_subjectivity_period`

*[Modified in Izar:EIP8558]*

*Note*: The total is the stake of the core, whose votes justify. A departure
from the core funds no entry, so exit, activation and consolidation churn keep
their weights. Core entry churn already counts a displaced validator's balance
twice, so it counts at weight 1/3.

```python
def compute_weak_subjectivity_period(state: BeaconState) -> Epoch:
    """
    Returns the weak subjectivity period for the current ``state``.
    This computation takes into account the effect of:
        - exit churn (weighted 2/3)
        - activation churn (weighted 1/3)
        - consolidation churn (weighted 1)
        - core entry churn (weighted 1/3)
    """
    # [Modified in Izar:EIP8558]
    t = get_total_core_balance(state)
    delta = (
        2 * get_exit_churn_limit(state) // 3
        # [Modified in Izar:EIP8558]
        + get_validator_deposit_churn_limit(state) // 3
        + get_consolidation_churn_limit(state)
        # [New in Izar:EIP8558]
        + get_core_entry_churn_limit(state) // 3
    )
    epochs_for_validator_set_churn = Epoch(SAFETY_DECAY * t // (2 * delta * 100))
    return MIN_VALIDATOR_WITHDRAWABILITY_DELAY + epochs_for_validator_set_churn
```

<details>
<summary>Diff from Gloas</summary>

```diff
 def compute_weak_subjectivity_period(state: BeaconState) -> Epoch:
     """
     Returns the weak subjectivity period for the current ``state``.
     This computation takes into account the effect of:
         - exit churn (weighted 2/3)
         - activation churn (weighted 1/3)
         - consolidation churn (weighted 1)
+        - core entry churn (weighted 1/3)
     """
-    t = get_total_active_balance(state)
+    t = get_total_core_balance(state)
     delta = (
         2 * get_exit_churn_limit(state) // 3
-        + get_activation_churn_limit(state) // 3
+        + get_validator_deposit_churn_limit(state) // 3
         + get_consolidation_churn_limit(state)
+        + get_core_entry_churn_limit(state) // 3
     )
     epochs_for_validator_set_churn = Epoch(SAFETY_DECAY * t // (2 * delta * 100))
     return MIN_VALIDATOR_WITHDRAWABILITY_DELAY + epochs_for_validator_set_churn
```

</details>

A brief reference for what these values look like in practice, with an orbit of
`ORBIT_SIZE` validators of 32 ETH each:

| Safety Decay | Total Core Balance (ETH) | Weak Sub. Period (Epochs) |
| -----------: | -----------------------: | ------------------------: |
|           10 |                1,048,576 |                       422 |
|           10 |                2,097,152 |                       465 |
|           10 |                4,194,304 |                       495 |
|           10 |                8,388,608 |                       495 |
|           10 |               16,777,216 |                       495 |
