from .typing import PresetBaseName, SpecForkName

#
# SpecForkName
#

# Some of the Spec module functionality is exposed here to deal with phase-specific changes.
PHASE0 = SpecForkName("phase0")
ALTAIR = SpecForkName("altair")
BELLATRIX = SpecForkName("bellatrix")
CAPELLA = SpecForkName("capella")
DENEB = SpecForkName("deneb")
ELECTRA = SpecForkName("electra")
FULU = SpecForkName("fulu")
GLOAS = SpecForkName("gloas")
HEZE = SpecForkName("heze")
# Izar is not a test target of its own: the PQ tests cover it
IZAR = SpecForkName("izar")

# Experimental phases (not included in default "ALL_PHASES"):
EIP7805 = SpecForkName("eip7805")
EIP8025 = SpecForkName("eip8025")
EIP8148 = SpecForkName("eip8148")
EIP8205 = SpecForkName("eip8205")
PQ = SpecForkName("pq")

#
# SpecFork settings
#

# The forks that are deployed on Mainnet
MAINNET_FORKS = (PHASE0, ALTAIR, BELLATRIX, CAPELLA, DENEB, ELECTRA, FULU)
# The forks that pytest can run with.
# Note: when adding a new fork here, all tests from previous forks with decorator `with_X_and_later`
#       will run on the new fork. To skip this behaviour, add the fork to `ALLOWED_TEST_RUNNER_FORKS`
ALL_PHASES = (
    # Formal forks
    *MAINNET_FORKS,
    GLOAS,
    HEZE,
    # Experimental patches
    EIP7805,
    EIP8025,
    EIP8148,
    EIP8205,
    PQ,
)
# The forks that have light client specs
LIGHT_CLIENT_TESTING_FORKS = [item for item in MAINNET_FORKS if item != PHASE0] + [GLOAS]
# The forks that output to the test vectors.
TESTGEN_FORKS = (*MAINNET_FORKS, GLOAS, HEZE, PQ)
# Forks allowed in the test runner `--fork` flag, to fail fast in case of typos
ALLOWED_TEST_RUNNER_FORKS = ALL_PHASES

# NOTE: the same definition as in `pysetup/md_doc_paths.py`
PREVIOUS_FORK_OF = {
    # post_fork_name: pre_fork_name
    PHASE0: None,
    ALTAIR: PHASE0,
    BELLATRIX: ALTAIR,
    CAPELLA: BELLATRIX,
    DENEB: CAPELLA,
    ELECTRA: DENEB,
    FULU: ELECTRA,
    GLOAS: FULU,
    HEZE: GLOAS,
    IZAR: HEZE,
    # Experimental patches
    EIP7805: HEZE,
    EIP8025: GLOAS,
    EIP8148: HEZE,
    EIP8205: HEZE,
    PQ: IZAR,
}

# For fork transition tests
POST_FORK_OF = {
    # pre_fork_name: post_fork_name
    PHASE0: ALTAIR,
    ALTAIR: BELLATRIX,
    BELLATRIX: CAPELLA,
    CAPELLA: DENEB,
    DENEB: ELECTRA,
    ELECTRA: FULU,
    FULU: GLOAS,
    GLOAS: HEZE,
    # A Heze state is upgraded to PQ through Izar at the same epoch
    HEZE: PQ,
}

ALL_PRE_POST_FORKS = POST_FORK_OF.items()
DENEB_TRANSITION_UPGRADES_AND_AFTER = {
    key: value for key, value in POST_FORK_OF.items() if key not in [PHASE0, ALTAIR, BELLATRIX]
}
ELECTRA_TRANSITION_UPGRADES_AND_AFTER = {
    key: value
    for key, value in POST_FORK_OF.items()
    if key not in [PHASE0, ALTAIR, BELLATRIX, CAPELLA]
}
AFTER_DENEB_PRE_POST_FORKS = DENEB_TRANSITION_UPGRADES_AND_AFTER.items()
AFTER_ELECTRA_PRE_POST_FORKS = ELECTRA_TRANSITION_UPGRADES_AND_AFTER.items()

#
# Config and Preset
#
MAINNET = PresetBaseName("mainnet")
MINIMAL = PresetBaseName("minimal")

#
# Number
#
UINT64_MAX = 2**64 - 1
