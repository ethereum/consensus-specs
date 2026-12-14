from collections.abc import Callable, Sequence
from copy import deepcopy
from dataclasses import dataclass
from random import Random
from types import CellType, FunctionType, ModuleType
from typing import Any

import pytest
from frozendict import frozendict
from lru import LRU

from eth_consensus_specs.test.utils.yield_generator import MultiPhaseResult, vector_test
from eth_consensus_specs.utils import bls, xmss

from .exceptions import SkippedTest
from .helpers.constants import (
    ALL_PHASES,
    ALLOWED_TEST_RUNNER_FORKS,
    ALTAIR,
    BELLATRIX,
    CAPELLA,
    DENEB,
    EIP7805,
    EIP8025,
    EIP8148,
    EIP8205,
    ELECTRA,
    FULU,
    GLOAS,
    HEZE,
    LIGHT_CLIENT_TESTING_FORKS,
    MINIMAL,
    PHASE0,
    POST_FORK_OF,
    PQ,
)
from .helpers.forks import is_post_electra, is_post_fork, is_post_gloas
from .helpers.genesis import create_genesis_state
from .helpers.pq.registrations import register_xmss_pubkeys
from .helpers.specs import (
    spec_targets,
)
from .helpers.typing import (
    Spec,
    SpecForks,
)
from .utils import (
    with_meta_tags,
)

# Without pytest CLI arg or pyspec-test-generator 'preset' argument, this will be the config to apply.
DEFAULT_TEST_PRESET = MINIMAL

# Without pytest CLI arg or pyspec-test-generator 'run-phase' argument, this will be the config to apply.
DEFAULT_PYTEST_FORKS = ALL_PHASES


@dataclass(frozen=True)
class ForkMeta:
    pre_fork_name: str
    post_fork_name: str
    fork_epoch: int


def _prepare_state(
    balances_fn: Callable[[Any], Sequence[int]],
    threshold_fn: Callable[[Any], int],
    spec: Spec,
    phases: SpecForks,
    builder_count: int,
):
    balances = balances_fn(spec)
    activation_threshold = threshold_fn(spec)
    state = create_genesis_state(
        spec=spec,
        validator_balances=balances,
        activation_threshold=activation_threshold,
        builder_count=builder_count,
    )
    return state


_custom_state_cache_dict = LRU(size=10)


def with_custom_state(
    balances_fn: Callable[[Any], Sequence[int]],
    threshold_fn: Callable[[Any], int],
    builder_count: int = 8,
):
    def deco(fn):
        def entry(*args, spec: Spec, phases: SpecForks, **kw):
            # make a key for the state, unique to the fork + config (incl preset choice) and balances/activations
            key = (
                spec.fork,
                spec.config.__hash__(),
                spec.__file__,
                balances_fn,
                threshold_fn,
                builder_count,
            )
            if key not in _custom_state_cache_dict:
                state = _prepare_state(balances_fn, threshold_fn, spec, phases, builder_count)
                _custom_state_cache_dict[key] = state

            # Take an entry out of the LRU. A state is mutable here, so the test
            # gets a copy and the cached one stays as it was prepared.
            state = _custom_state_cache_dict[key].copy()
            kw["state"] = state
            return fn(*args, spec=spec, phases=phases, **kw)

        return entry

    return deco


def default_activation_threshold(spec: Spec):
    """
    Helper method to use the default balance activation threshold for state creation for tests.
    Usage: `@with_custom_state(threshold_fn=default_activation_threshold, ...)`
    """
    if is_post_electra(spec):
        return spec.MIN_ACTIVATION_BALANCE
    else:
        return spec.MAX_EFFECTIVE_BALANCE


def zero_activation_threshold(spec: Spec):
    """
    Helper method to use 0 gwei as the activation threshold for state creation for tests.
    Usage: `@with_custom_state(threshold_fn=zero_activation_threshold, ...)`
    """
    return 0


def default_balances(spec: Spec, num_validators=None):
    """
    Helper method to create a series of default balances.
    Usage: `@with_custom_state(balances_fn=default_balances, ...)`
    """
    if num_validators is None:
        num_validators = spec.Uint64(spec.SLOTS_PER_EPOCH * 8)
    return [spec.MAX_EFFECTIVE_BALANCE] * num_validators


def default_balances_electra(spec: Spec):
    """
    Helper method to create a series of default balances for Electra.
    Usage: `@with_custom_state(balances_fn=default_balances_electra, ...)`
    """
    if not is_post_electra(spec):
        return default_balances(spec)

    num_validators = spec.Uint64(spec.SLOTS_PER_EPOCH * 8)
    return [spec.MAX_EFFECTIVE_BALANCE_ELECTRA] * num_validators


def get_max_activation_churn_limit(spec: Spec):
    """
    Return the maximum number of validators that can be activated per epoch.
    """
    if is_post_gloas(spec):
        return spec.config.MAX_PER_EPOCH_ACTIVATION_CHURN_LIMIT_GLOAS // spec.MIN_ACTIVATION_BALANCE
    if is_post_electra(spec):
        return spec.config.MAX_PER_EPOCH_ACTIVATION_EXIT_CHURN_LIMIT // spec.MIN_ACTIVATION_BALANCE
    return spec.config.MAX_PER_EPOCH_ACTIVATION_CHURN_LIMIT


def scaled_churn_balances_min_churn_limit(spec: Spec):
    """
    Helper method to create enough validators to scale the churn limit.
    (This is *firmly* over the churn limit -- thus the +2 instead of just +1)
    See the second argument of ``max`` in ``get_validator_churn_limit``.
    Usage: `@with_custom_state(balances_fn=scaled_churn_balances_min_churn_limit, ...)`
    """
    num_validators = spec.Uint64(
        spec.config.CHURN_LIMIT_QUOTIENT * (spec.config.MIN_PER_EPOCH_CHURN_LIMIT + 2)
    )
    return [spec.MAX_EFFECTIVE_BALANCE] * num_validators


def scaled_churn_balances_equal_activation_churn_limit(spec: Spec):
    """
    Helper method to create enough validators to scale the churn limit.
    Usage: `@with_custom_state(balances_fn=scaled_churn_balances_equal_activation_churn_limit, ...)`
    """
    if is_post_gloas(spec):
        num_validators = spec.Uint64(
            spec.config.CHURN_LIMIT_QUOTIENT_GLOAS
            * spec.config.MAX_PER_EPOCH_ACTIVATION_CHURN_LIMIT_GLOAS
            // spec.MIN_ACTIVATION_BALANCE
        )
        return [spec.MIN_ACTIVATION_BALANCE] * num_validators

    num_validators = spec.Uint64(
        spec.config.CHURN_LIMIT_QUOTIENT * get_max_activation_churn_limit(spec)
    )
    return [spec.MAX_EFFECTIVE_BALANCE] * num_validators


def scaled_churn_balances_exceed_activation_churn_limit(spec: Spec):
    """
    Helper method to create enough validators to scale the churn limit.
    (This is *firmly* over the churn limit -- thus the +2 instead of just +1)
    Usage: `@with_custom_state(balances_fn=scaled_churn_balances_exceed_activation_churn_limit, ...)`
    """
    if is_post_gloas(spec):
        num_validators = spec.Uint64(
            spec.config.CHURN_LIMIT_QUOTIENT_GLOAS
            * (
                spec.config.MAX_PER_EPOCH_ACTIVATION_CHURN_LIMIT_GLOAS
                + 2 * spec.EFFECTIVE_BALANCE_INCREMENT
            )
            // spec.MIN_ACTIVATION_BALANCE
        )
        return [spec.MIN_ACTIVATION_BALANCE] * num_validators

    num_validators = spec.Uint64(
        spec.config.CHURN_LIMIT_QUOTIENT * (get_max_activation_churn_limit(spec) + 2)
    )
    return [spec.MAX_EFFECTIVE_BALANCE] * num_validators


def scaled_churn_balances_exceed_activation_exit_churn_limit(spec: Spec):
    """
    Helper method to create enough validators to scale the churn limit.
    (The number of validators is double the amount need for the max activation/exit churn limit)
    Usage: `@with_custom_state(balances_fn=scaled_churn_balances_exceed_activation_churn_limit, ...)`
    """
    if is_post_gloas(spec):
        num_validators = spec.Uint64(
            2
            * spec.config.CHURN_LIMIT_QUOTIENT_GLOAS
            * spec.config.MAX_PER_EPOCH_ACTIVATION_CHURN_LIMIT_GLOAS
            // spec.MIN_ACTIVATION_BALANCE
        )
        return [spec.MIN_ACTIVATION_BALANCE] * num_validators

    num_validators = spec.Uint64(
        2
        * spec.config.CHURN_LIMIT_QUOTIENT
        * spec.config.MAX_PER_EPOCH_ACTIVATION_EXIT_CHURN_LIMIT
        // spec.MIN_ACTIVATION_BALANCE
    )
    return [spec.MIN_ACTIVATION_BALANCE] * num_validators


with_state = with_custom_state(default_balances, default_activation_threshold)


def low_balances(spec: Spec):
    """
    Helper method to create a series of low balances.
    Usage: `@with_custom_state(balances_fn=low_balances, ...)`
    """
    num_validators = spec.Uint64(spec.SLOTS_PER_EPOCH * 8)
    # Technically the balances cannot be this low starting from genesis, but it is useful for testing
    low_balance = 18 * 10**9
    return [low_balance] * num_validators


def misc_balances(spec: Spec):
    """
    Helper method to create a series of balances that includes some misc. balances.
    Usage: `@with_custom_state(balances_fn=misc_balances, ...)`
    """
    num_validators = spec.Uint64(spec.SLOTS_PER_EPOCH * 8)
    balances = [spec.MAX_EFFECTIVE_BALANCE * 2 * i // num_validators for i in range(num_validators)]
    rng = Random(1234)
    rng.shuffle(balances)
    return balances


def misc_balances_electra(spec: Spec):
    """
    Helper method to create a series of balances that includes some misc. balances for Electra.
    Usage: `@with_custom_state(balances_fn=misc_balances, ...)`
    """
    if not is_post_electra(spec):
        return misc_balances(spec)

    num_validators = spec.Uint64(spec.SLOTS_PER_EPOCH * 8)
    balances = [
        spec.MAX_EFFECTIVE_BALANCE_ELECTRA * 2 * i // num_validators for i in range(num_validators)
    ]
    rng = Random(1234)
    rng.shuffle(balances)
    return balances


def misc_balances_in_default_range_with_many_validators(spec: Spec):
    """
    Helper method to create a series of balances that includes some misc. balances but
    none that are below the ``EJECTION_BALANCE``.
    """
    # Double validators to facilitate randomized testing
    num_validators = spec.Uint64(spec.SLOTS_PER_EPOCH * 8 * 2)
    floor = spec.config.EJECTION_BALANCE + spec.EFFECTIVE_BALANCE_INCREMENT
    balances = [
        max(spec.MAX_EFFECTIVE_BALANCE * 2 * i // num_validators, floor)
        for i in range(num_validators)
    ]
    rng = Random(1234)
    rng.shuffle(balances)
    return balances


def one_validator_one_gwei_balances(spec: Spec):
    """
    Helper method to create a single validator with 1 Gwei balance,
    among other validators with default balances.
    """
    balances = default_balances(spec)
    balances[0] = 1
    return balances


def large_validator_set(spec: Spec):
    """
    Helper method to create a large series of default balances.
    Usage: `@with_custom_state(balances_fn=default_balances, ...)`
    """
    num_validators = spec.Uint64(
        2 * spec.SLOTS_PER_EPOCH * spec.MAX_COMMITTEES_PER_SLOT * spec.TARGET_COMMITTEE_SIZE
    )
    return [spec.MAX_EFFECTIVE_BALANCE] * num_validators


def single_phase(fn):
    """
    Decorator that filters out the phases data.
    most state tests only focus on behavior of a single phase (the "spec").
    This decorator is applied as part of spec_state_test(fn).
    """

    def entry(*args, **kw):
        if "phases" in kw:
            kw.pop("phases")
        return fn(*args, **kw)

    return entry


is_pytest = True
is_generator = False


def dump_skipping_message(reason: str) -> None:
    message = f"[Skipped test] {reason}"
    if is_pytest:
        pytest.skip(message, allow_module_level=True)
    else:
        raise SkippedTest(message)


def description(case_description: str):
    def entry(fn):
        return with_meta_tags({"description": case_description})(fn)

    return entry


def spec_test(fn):
    # Bls switch must be wrapped by vector_test,
    # to fully go through the yielded bls switch data, before setting back the BLS setting.
    # A test may apply BLS overrides such as @always_bls,
    #  but if it yields data (n.b. @always_bls yields the bls setting), it should be wrapped by this decorator.
    #  This is why @always_bls has its own bls switch, since the override is beyond the reach of the outer switch.
    return vector_test(bls_switch(fn))


# shorthand for decorating @spec_test @with_state @single_phase
def spec_state_test(fn):
    return spec_test(with_state(with_matching_spec_config()(single_phase(fn))))


def spec_configured_state_test(conf, *, activate_at_genesis: bool = False):
    """
    If ``activate_at_genesis`` is True, set every ``*_FORK_EPOCH`` up to and
    including the spec module's own fork to 0 so the emitted ``config.cfg``
    matches the state's SSZ shape. Entries in ``conf`` win on conflict.
    """
    if not activate_at_genesis:
        overrides = _with_config_overrides_emit(conf)

        def decorator(fn):
            return spec_test(overrides(with_state(single_phase(fn))))

        return decorator

    def decorator(fn):
        def wrapper(*args, spec: Spec, **kw):
            activate_forks = {
                f"{f.upper()}_FORK_EPOCH": 0
                for f in ALL_PHASES
                if f != PHASE0 and is_post_fork(spec.fork, f)
            }
            combined = {**activate_forks, **conf}
            return _with_config_overrides_emit(combined)(fn)(*args, spec=spec, **kw)

        return spec_test(with_state(single_phase(wrapper)))

    return decorator


def _check_current_version(spec, state, version_name):
    fork_version_field = version_name.upper() + "_FORK_VERSION"
    try:
        fork_version = getattr(spec.config, fork_version_field)
    except Exception:
        return False
    else:
        return state.fork.current_version == fork_version


def config_fork_epoch_overrides(spec, state):
    if state.fork.current_version == spec.config.GENESIS_FORK_VERSION:
        return {}

    for fork in ALL_PHASES:
        if fork != PHASE0 and _check_current_version(spec, state, fork):
            overrides = {}
            for f in ALL_PHASES:
                if f != PHASE0 and is_post_fork(fork, f):
                    overrides[f.upper() + "_FORK_EPOCH"] = spec.GENESIS_EPOCH
            return overrides


def with_matching_spec_config(emitted_fork=None):
    def decorator(fn):
        def wrapper(*args, spec: Spec, **kw):
            overrides = config_fork_epoch_overrides(spec, kw["state"])
            deco = _with_config_overrides_emit(overrides, emitted_fork)
            return deco(fn)(*args, spec=spec, **kw)

        return wrapper

    return decorator


def spec_state_test_with_matching_config(fn):
    return spec_test(with_state(with_matching_spec_config()(single_phase(fn))))


def expect_assertion_error(fn):
    bad = False
    try:
        fn()
        bad = True
    except AssertionError:
        pass
    except IndexError:
        # Index errors are special; the spec is not explicit on bound checking, an IndexError is like a failed assert.
        pass
    if bad:
        raise AssertionError("expected an assertion error, but got none.")


def never_bls(fn):
    """
    Decorator to apply on ``bls_switch`` decorator to force BLS de-activation. Useful to mark tests as BLS-ignorant.
    This decorator may only be applied to yielding spec test functions, and should be wrapped by vector_test,
     as the yielding needs to complete before setting back the BLS setting.
    """

    def entry(*args, **kw):
        # override bls setting
        kw["bls_active"] = False
        kw["xmss_active"] = False
        return bls_switch(fn)(*args, **kw)

    return with_meta_tags({"bls_setting": 2})(entry)


def always_bls(fn):
    """
    Decorator to apply on ``bls_switch`` decorator to force BLS activation. Useful to mark tests as BLS-dependent.
    This decorator may only be applied to yielding spec test functions, and should be wrapped by vector_test,
     as the yielding needs to complete before setting back the BLS setting.
    """

    def entry(*args, **kw):
        # override bls setting
        kw["bls_active"] = True
        kw["xmss_active"] = True
        return bls_switch(fn)(*args, **kw)

    return with_meta_tags({"bls_setting": 1})(entry)


def bls_switch(fn):
    """
    Decorator to make a function execute with BLS and XMSS ON, or off.
    Based on optional bool arguments ``bls_active`` and ``xmss_active``, passed to the function at runtime.
    This decorator may only be applied to yielding spec test functions, and should be wrapped by vector_test,
     as the yielding needs to complete before setting back the BLS setting.
    """

    def entry(*args, **kw):
        old_bls_state = bls.bls_active
        old_xmss_state = xmss.xmss_active
        bls.bls_active = kw.pop("bls_active", True)
        xmss.xmss_active = kw.pop("xmss_active", True)
        res = fn(*args, **kw)
        if res is not None:
            yield from res
        bls.bls_active = old_bls_state
        xmss.xmss_active = old_xmss_state

    return entry


def with_all_phases(fn):
    """
    A decorator for running a test with every phase
    """
    return with_phases(ALL_PHASES)(fn)


def with_all_phases_from(earliest_phase, all_phases=ALL_PHASES):
    """
    A decorator factory for running a tests with every phase starting at `earliest_phase`
    excluding the ones listed.
    """

    def decorator(fn):
        return with_phases([phase for phase in all_phases if is_post_fork(phase, earliest_phase)])(
            fn
        )

    return decorator


def with_all_phases_from_except(earliest_phase, except_phases=None):
    """
    A decorator factory for running a tests with every phase except the ones listed
    """
    return with_all_phases_from(
        earliest_phase, [phase for phase in ALL_PHASES if phase not in except_phases]
    )


def with_all_phases_from_to(from_phase, to_phase, other_phases=None, all_phases=ALL_PHASES):
    """
    A decorator factory for running a tests with every phase
    from a given start phase up to and excluding a given end phase
    """

    def decorator(fn):
        return with_phases(
            [
                phase
                for phase in all_phases
                if (
                    phase != to_phase
                    and is_post_fork(to_phase, phase)
                    and is_post_fork(phase, from_phase)
                )
            ],
            other_phases=other_phases,
        )(fn)

    return decorator


def with_all_phases_except(exclusion_phases):
    """
    A decorator factory for running a tests with every phase except the ones listed
    """

    def decorator(fn):
        return with_phases([phase for phase in ALL_PHASES if phase not in exclusion_phases])(fn)

    return decorator


def _get_preset_targets(kw):
    preset_name = DEFAULT_TEST_PRESET
    if "preset" in kw:
        preset_name = kw.pop("preset")
    return spec_targets[preset_name]


def _get_run_phases(phases, kw, other_phases=None):
    """
    Return the fork names for the base `spec` in test cases
    """
    if "phase" in kw:
        # Limit phases if one explicitly specified
        phase = kw.pop("phase")
        if phase not in phases:
            dump_skipping_message(f"doesn't support this fork: {phase}")
            return None
        run_phases = [phase]
    else:
        # If pytest `--fork` flag is set, filter out the rest of the forks
        run_phases = set(phases).intersection(DEFAULT_PYTEST_FORKS)
        # Fork/transition tests run on the pre-fork but emit output under the
        # post-fork (carried via `other_phases`). If the post-fork is selected
        # but the pre-fork isn't, still run — the dump-level filter decides
        # whether the resolved output fork is written.
        if not run_phases and other_phases and set(other_phases).intersection(DEFAULT_PYTEST_FORKS):
            run_phases = set(phases)

    return run_phases


def _get_available_phases(run_phases, other_phases):
    """
    Return the available fork names for multi-phase tests
    """
    available_phases = set(run_phases)
    if other_phases is not None:
        available_phases |= set(other_phases)
    return available_phases


def _run_test_case_with_phases(fn, phases, other_phases, kw, args, is_fork_transition=False):
    run_phases = _get_run_phases(phases, kw, other_phases=other_phases)

    if len(run_phases) == 0:
        if not is_fork_transition:
            dump_skipping_message("none of the recognized phases are executable, skipping test.")
        return None

    available_phases = _get_available_phases(run_phases, other_phases)

    targets = _get_preset_targets(kw)

    # Populate all phases for multi-phase tests
    phase_dir = {}
    for phase in available_phases:
        phase_dir[phase] = targets[phase]

    # Return is ignored whenever multiple phases are ran.
    # This return is for test generators to emit python generators (yielding test vector outputs)

    if is_pytest and is_generator:
        results: MultiPhaseResult = {}

        for phase in run_phases:
            ret = fn(*args, spec=targets[phase], phases=phase_dir, **kw)
            results[phase] = ret

        return results

    for phase in run_phases:
        ret = fn(*args, spec=targets[phase], phases=phase_dir, **kw)

    return ret


def with_phases(phases, other_phases=None):
    """
    Decorator factory that returns a decorator that runs a test for the appropriate phases.
    Additional phases that do not initially run, but are made available through the test, are optional.
    """

    def decorator(fn):
        def wrapper(*args, **kw):
            if "fork_metas" in kw:
                fork_metas = kw.pop("fork_metas")
                if "phase" in kw:
                    # When running test generator, it sets specific `phase`
                    phase = kw["phase"]
                    _phases = [phase]
                    if phase in POST_FORK_OF:
                        _other_phases = [POST_FORK_OF[phase]]
                    else:
                        _other_phases = None
                    ret = _run_test_case_with_phases(
                        fn, _phases, _other_phases, kw, args, is_fork_transition=True
                    )
                # When running pytest, go through `fork_metas` instead of using `phases`
                elif is_pytest and is_generator:
                    # In generator mode, accumulate results from all fork_metas
                    # so that each fork transition produces a test vector.
                    accumulated = {}
                    for fork_meta in fork_metas:
                        if fork_meta.post_fork_name not in DEFAULT_PYTEST_FORKS:
                            continue
                        _phases = [fork_meta.pre_fork_name]
                        _other_phases = [fork_meta.post_fork_name]
                        ret = _run_test_case_with_phases(
                            fn, _phases, _other_phases, kw, args, is_fork_transition=True
                        )
                        if isinstance(ret, dict):
                            accumulated.update(ret)
                    ret = accumulated or None
                else:
                    ret = None
                    for fork_meta in fork_metas:
                        if fork_meta.post_fork_name not in DEFAULT_PYTEST_FORKS:
                            continue
                        _phases = [fork_meta.pre_fork_name]
                        _other_phases = [fork_meta.post_fork_name]
                        ret = _run_test_case_with_phases(
                            fn, _phases, _other_phases, kw, args, is_fork_transition=True
                        )
            else:
                ret = _run_test_case_with_phases(fn, phases, other_phases, kw, args)
            return ret

        return wrapper

    return decorator


def with_presets(preset_bases, reason=None):
    available_presets = set(preset_bases)

    def decorator(fn):
        def wrapper(*args, spec: Spec, **kw):
            if spec.config.PRESET_BASE not in available_presets:
                message = f"doesn't support this preset base: {spec.config.PRESET_BASE}."
                if reason is not None:
                    message = f"{message} Reason: {reason}"
                dump_skipping_message(message)
                return None

            return fn(*args, spec=spec, **kw)

        return wrapper

    return decorator


with_light_client = with_phases(LIGHT_CLIENT_TESTING_FORKS)

with_altair_and_later = with_all_phases_from(ALTAIR)
with_bellatrix_and_later = with_all_phases_from(BELLATRIX)
with_capella_and_later = with_all_phases_from(CAPELLA)
with_deneb_and_later = with_all_phases_from(DENEB)
with_electra_and_later = with_all_phases_from(ELECTRA)
with_fulu_and_later = with_all_phases_from(FULU, all_phases=ALLOWED_TEST_RUNNER_FORKS)
with_gloas_and_later = with_all_phases_from(GLOAS, all_phases=ALLOWED_TEST_RUNNER_FORKS)
with_heze_and_later = with_all_phases_from(HEZE, all_phases=ALLOWED_TEST_RUNNER_FORKS)
with_eip7805_and_later = with_all_phases_from(EIP7805, all_phases=ALLOWED_TEST_RUNNER_FORKS)
with_eip8025_and_later = with_all_phases_from(EIP8025, all_phases=ALLOWED_TEST_RUNNER_FORKS)
with_eip8148_and_later = with_all_phases_from(EIP8148, all_phases=ALLOWED_TEST_RUNNER_FORKS)
with_eip8205_and_later = with_all_phases_from(EIP8205, all_phases=ALLOWED_TEST_RUNNER_FORKS)
with_pq_and_later = with_all_phases_from(PQ, all_phases=ALLOWED_TEST_RUNNER_FORKS)

with_bellatrix_only = with_phases([BELLATRIX])
with_electra_only = with_phases([ELECTRA])


class quoted_str(str):
    pass


def _get_basic_value(v: Any) -> Any:
    """
    Deeply convert a value to a form consisting of Python built-in types.
    """
    if isinstance(v, int):
        return int(v)
    elif isinstance(v, bytes):
        return bytes(bytearray(v))
    elif isinstance(v, list | tuple):
        return [_get_basic_value(v) for v in v]
    elif isinstance(v, dict | frozendict):
        return {k: _get_basic_value(v) for k, v in dict(v).items()}
    else:
        return quoted_str(v)


def get_copy_of_spec(spec):
    """
    A spec whose config can be overridden without disturbing the original.

    The types are the original's, not copies of them. Re-executing the module
    would define a second set of classes, and a `Slot` from one set does not
    meet a `Slot` from the other -- so a state prepared before the override
    could not be handed to a function after it.

    Only the functions are remade with a namespace and closures of their own,
    which is what lets them read the overridden config. Everything else is
    shared, so a value made under either spec is at home in both.
    """
    module = ModuleType(spec.__name__)
    namespace = module.__dict__
    namespace.update(vars(spec))

    def copy_value(value):
        if isinstance(value, LRU):
            return LRU(size=value.get_size())
        if value.__globals__ is not vars(spec):
            return value

        closure = value.__closure__
        if closure is not None:
            closure = tuple(CellType(copy_value(cell.cell_contents)) for cell in closure)

        return FunctionType(value.__code__, namespace, value.__name__, value.__defaults__, closure)

    for name, value in list(namespace.items()):
        if isinstance(value, FunctionType):
            namespace[name] = copy_value(value)

    # Preserve existing config overrides
    module.config = deepcopy(spec.config)

    return module


def spec_with_config_overrides(spec, config_overrides):
    # apply our overrides to a copy of it, and apply it to the spec
    config = spec.config._asdict()
    config.update((k, config_overrides[k]) for k in config.keys() & config_overrides.keys())
    config_types = spec.Configuration.__annotations__
    modified_config = {k: config_types[k](v) for k, v in config.items()}

    spec.config = spec.Configuration(**modified_config)

    # To output the changed config in a format compatible with yaml test vectors,
    # the dict SSZ objects have to be converted into Python built-in types.
    output_config = _get_basic_value(modified_config)

    return spec, output_config


def with_config_overrides(config_overrides):
    """
    WARNING: the spec_test decorator must wrap this, to ensure the decorated test actually runs.

    This is a decorator that applies a dict of config value overrides to the spec during execution.
    """

    def decorator(fn):
        def wrapper(*args, spec: Spec, **kw):
            # Apply config overrides to spec
            spec, _ = spec_with_config_overrides(get_copy_of_spec(spec), config_overrides)

            # Apply config overrides to additional phases, if present
            if "phases" in kw:
                phases = {}
                for fork in kw["phases"]:
                    phases[fork], _ = spec_with_config_overrides(
                        get_copy_of_spec(kw["phases"][fork]), config_overrides
                    )
                kw["phases"] = phases

            # Run the function
            return fn(*args, spec=spec, **kw)

        return wrapper

    return decorator


def _with_config_overrides_emit(config_overrides, emitted_fork=None):
    """
    WARNING: the spec_test decorator must wrap this, to ensure the decorated test actually runs.
    This decorator forces the test to yield, and pytest doesn't run generator tests, and instead silently passes it.
    Use 'spec_configured_state_test' instead of 'spec_state_test' if you are unsure.

    This is a decorator that applies a dict of config value overrides to the spec during execution.
    """

    def decorator(fn):
        def wrapper(*args, spec: Spec, **kw):
            # Apply config overrides to spec
            spec, output_config = spec_with_config_overrides(
                get_copy_of_spec(spec), config_overrides
            )

            # Apply config overrides to additional phases, if present
            if "phases" in kw:
                phases = {}
                for fork in kw["phases"]:
                    phases[fork], output = spec_with_config_overrides(
                        get_copy_of_spec(kw["phases"][fork]), config_overrides
                    )
                    if emitted_fork == fork:
                        output_config = output
                kw["phases"] = phases

            # Emit requested spec (with overrides)
            yield "config", "cfg", output_config

            # Run the function
            out = fn(*args, spec=spec, **kw)

            # If it's not returning None like a normal test function,
            # it's generating things, and we need to complete it before setting back the config.
            if out is not None:
                yield from out

        return wrapper

    return decorator


def with_fork_config_emit(config_overrides, post_fork, fork_epoch=0):
    """
    WARNING: the spec_test decorator must wrap this, as it wraps ``_with_config_overrides_emit``.

    For a fork test, which runs on the fork before ``post_fork``: apply ``config_overrides``
    with every fork before ``post_fork`` at epoch 0 and ``post_fork`` at ``fork_epoch``, and emit
    the ``post_fork`` config, so that the emitted ``config.cfg`` schedules the upgrade the case
    makes. The ``pre`` state the test yields must be at ``fork_epoch``.
    """
    fork_epochs = fork_epochs_at_genesis(post_fork)
    fork_epochs[f"{post_fork.upper()}_FORK_EPOCH"] = fork_epoch
    emit = _with_config_overrides_emit({**config_overrides, **fork_epochs}, emitted_fork=post_fork)

    def decorator(fn):
        def wrapper(*args, spec: Spec, **kw):
            for part in fn(*args, spec=spec, **kw):
                if part[0] == "pre":
                    assert spec.get_current_epoch(part[-1]) == fork_epoch
                yield part

        return emit(wrapper)

    return decorator


def fork_epochs_at_genesis(fork):
    """
    Config overrides that put every fork up to and including ``fork`` at epoch 0. Unlike
    ``activate_at_genesis``, entries passed through ``spec_configured_state_test(conf)`` apply
    before ``with_state`` builds the state, so the state is built under the emitted config.
    """
    return {
        f"{f.upper()}_FORK_EPOCH": 0 for f in ALL_PHASES if f != PHASE0 and is_post_fork(fork, f)
    }


def only_generator(reason):
    def _decorator(inner):
        def _wrapper(*args, **kwargs):
            if not is_generator and is_pytest:
                dump_skipping_message(reason)
                return None
            return inner(*args, **kwargs)

        return _wrapper

    return _decorator


def with_test_suite_name(suite_name: str):
    def _decorator(inner):
        inner.suite_name = suite_name
        return inner

    return _decorator


#
# Fork transition state tests
#


def set_fork_metas(fork_metas: Sequence[ForkMeta]):
    def decorator(fn):
        def wrapper(*args, **kwargs):
            return fn(*args, fork_metas=fork_metas, **kwargs)

        return wrapper

    return decorator


def with_fork_metas(fork_metas: Sequence[ForkMeta], earlier_forks_at_genesis: bool = False):
    """
    A decorator to construct a "transition" test from one fork to another.

    Decorator takes a list of `ForkMeta` and each item defines `pre_fork_name`,
    `post_fork_name`, and `fork_epoch`.

    Decorator assumes a transition from the `pre_fork_name` fork to the
    `post_fork_name` fork. The user can supply a `fork_epoch` at which the
    fork occurs or they must compute one (yielding to the generator) during the test
    if more custom behavior is desired.

    A test using this decorator should expect to receive as parameters:
    `state`: the default state constructed for the `pre_fork_name` fork
        according to the `with_state` decorator.
    `fork_epoch`: the `fork_epoch` provided to this decorator, if given.
    `spec`: the version of the eth2 spec corresponding to `pre_fork_name`.
    `post_spec`: the version of the eth2 spec corresponding to `post_fork_name`.
    `pre_tag`: a function to tag data as belonging to `pre_fork_name` fork.
        Used to discriminate data during consumption of the generated spec tests.
    `post_tag`: a function to tag data as belonging to `post_fork_name` fork.
        Used to discriminate data during consumption of the generated spec tests.

    With ``earlier_forks_at_genesis``, a transition into PQ runs under a config
    that puts every earlier fork at epoch 0 and PQ at the meta's ``fork_epoch``,
    and its pre-state registers every validator's XMSS key.
    """
    run_yield_fork_meta = yield_fork_meta(fork_metas, earlier_forks_at_genesis)
    run_with_phases = with_phases(ALL_PHASES)
    run_set_fork_metas = set_fork_metas(fork_metas)

    def decorator(fn):
        return run_set_fork_metas(run_with_phases(spec_test(with_state(run_yield_fork_meta(fn)))))

    return decorator


def yield_fork_meta(fork_metas: Sequence[ForkMeta], earlier_forks_at_genesis: bool = False):
    """
    Yield meta fields to `meta.yaml` and pass post spec and meta fields to `fn`.
    """

    def decorator(fn):
        def wrapper(*args, **kw):
            phases = kw.pop("phases")
            spec = kw["spec"]
            try:
                fork_meta = next(filter(lambda m: m.pre_fork_name == spec.fork, fork_metas))
            except StopIteration:
                dump_skipping_message(f"doesn't support this fork: {spec.fork}")

            post_spec = phases[fork_meta.post_fork_name]

            if (
                earlier_forks_at_genesis
                and is_post_fork(post_spec.fork, PQ)
                and not is_post_fork(spec.fork, PQ)
            ):
                # Use the advertised transition schedule in both module copies
                overrides = {
                    **fork_epochs_at_genesis(spec.fork),
                    "PQ_FORK_EPOCH": fork_meta.fork_epoch,
                }
                spec, _ = spec_with_config_overrides(get_copy_of_spec(spec), overrides)
                post_spec, _ = spec_with_config_overrides(get_copy_of_spec(post_spec), overrides)
                kw["spec"] = spec

                # Registration must be in the emitted pre-state, not inserted
                # by do_fork after replay has already started
                register_xmss_pubkeys(spec, kw["state"])

            # Reset counter
            pre_fork_counter = 0

            def pre_tag(obj):
                nonlocal pre_fork_counter
                pre_fork_counter += 1
                return obj

            def post_tag(obj):
                return obj

            yield "post_fork", "meta", fork_meta.post_fork_name

            has_fork_epoch = False
            if fork_meta.fork_epoch:
                kw["fork_epoch"] = fork_meta.fork_epoch
                has_fork_epoch = True
                yield "fork_epoch", "meta", fork_meta.fork_epoch

            result = fn(
                *args,
                post_spec=post_spec,
                pre_tag=pre_tag,
                post_tag=post_tag,
                **kw,
            )
            if result is not None:
                for part in result:
                    if part[0] == "fork_epoch":
                        has_fork_epoch = True
                    yield part
            assert has_fork_epoch

            if pre_fork_counter > 0:
                yield "fork_block", "meta", pre_fork_counter - 1

        return wrapper

    return decorator
