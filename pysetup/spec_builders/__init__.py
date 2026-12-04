from .altair import AltairSpecBuilder
from .bellatrix import BellatrixSpecBuilder
from .capella import CapellaSpecBuilder
from .deneb import DenebSpecBuilder
from .eip7716 import EIP7716SpecBuilder
from .eip7805 import EIP7805SpecBuilder
from .eip8025 import EIP8025SpecBuilder
from .eip8148 import EIP8148SpecBuilder
from .eip8198 import EIP8198SpecBuilder
from .eip8205 import EIP8205SpecBuilder
from .eip8453 import EIP8453SpecBuilder
from .eip8483 import EIP8483SpecBuilder
from .electra import ElectraSpecBuilder
from .fulu import FuluSpecBuilder
from .gloas import GloasSpecBuilder
from .heze import HezeSpecBuilder
from .phase0 import Phase0SpecBuilder
from .pq import PQSpecBuilder

spec_builders = {
    builder.fork: builder
    for builder in (
        Phase0SpecBuilder,
        AltairSpecBuilder,
        BellatrixSpecBuilder,
        CapellaSpecBuilder,
        DenebSpecBuilder,
        ElectraSpecBuilder,
        FuluSpecBuilder,
        GloasSpecBuilder,
        HezeSpecBuilder,
        EIP7716SpecBuilder,
        EIP7805SpecBuilder,
        EIP8025SpecBuilder,
        EIP8148SpecBuilder,
        EIP8198SpecBuilder,
        EIP8205SpecBuilder,
        EIP8483SpecBuilder,
        PQSpecBuilder,
        EIP8453SpecBuilder,
    )
}
