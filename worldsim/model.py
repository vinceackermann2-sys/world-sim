"""Hierarchical composition: particles -> atoms -> molecules -> cells -> organisms.

Each level is built from the level below, and derived quantities (charge,
mass) are computed from constituents rather than stored -- so a carbon atom
built from 6p/6n/6e cannot silently disagree with its parts. Where naive
summation is known to be wrong (nuclear binding energy), that is explicit.
"""

from dataclasses import dataclass, field

from .catalog import Catalog
from .constants import ELECTRON_MASS_U, NEUTRON_MASS_U, PROTON_MASS_U

ANTIPARTICLE_PROTON_MASS_U = PROTON_MASS_U  # antiproton mass = proton mass (CPT)


@dataclass
class Atom:
    """An atom (or ion) specified by its constituent counts.

    ``binding_energy_u`` must be supplied from data for accurate masses:
    the sum of free nucleons/electrons overcounts a real carbon-12 atom by
    ~0.099 u (the nuclear binding energy, ~92 MeV). Default 0 reproduces
    the naive sum and is flagged via ``mass_is_naive_sum``.
    """

    element_id: str
    protons: int
    neutrons: int
    electrons: int
    binding_energy_u: float = 0.0
    antimatter: bool = False  # counts are magnitudes; antimatter flips charge sign (CPT: same masses)

    @property
    def charge_e(self) -> int:
        return (self.electrons - self.protons) if self.antimatter else (self.protons - self.electrons)

    @property
    def mass_number(self) -> int:
        return self.protons + self.neutrons

    @property
    def mass_u_naive(self) -> float:
        return (
            self.protons * PROTON_MASS_U
            + self.neutrons * NEUTRON_MASS_U
            + self.electrons * ELECTRON_MASS_U
        )

    @property
    def mass_u(self) -> float:
        return self.mass_u_naive - self.binding_energy_u

    @property
    def mass_is_naive_sum(self) -> bool:
        return self.binding_energy_u == 0.0

    @property
    def is_isotope_of(self) -> str:
        return self.element_id


def build_atom(
    elements: Catalog,
    element_id: str,
    neutrons: int,
    electrons: int | None = None,
    binding_energy_u: float = 0.0,
) -> Atom:
    """Build an atom from the element catalog: protons come from atomic number."""
    entry = elements.get(element_id)
    protons = int(entry["atomic_number"])
    if electrons is None:
        electrons = protons  # neutral atom
    return Atom(element_id, protons, neutrons, electrons, binding_energy_u)


def build_antihydrogen() -> Atom:
    """Antihydrogen: 1 antiproton + 1 positron. Same mass as hydrogen (CPT),
    opposite charge constituents (charge_e == 0 either way, magnitudes positive)."""
    return Atom(element_id="antihydrogen", protons=1, neutrons=0, electrons=1, antimatter=True)


def molar_mass_g_per_mol(elements: Catalog, composition: dict[str, int]) -> float:
    """Molar mass from element standard atomic weights (g/mol == u per atom)."""
    total = 0.0
    for element_id, count in composition.items():
        entry = elements.get(element_id)
        total += float(entry["atomic_mass_u"]) * count
    return total


@dataclass
class Molecule:
    """A molecule as an elemental composition. Structure/bonding is a
    separate, later layer (isomers share a composition but differ in
    properties -- e.g. glucose vs fructose)."""

    molecule_id: str
    composition: dict[str, int] = field(default_factory=dict)  # element_id -> count

    def atom_count(self) -> int:
        return sum(self.composition.values())


def build_molecule(catalog_entry_id: str, molecules: Catalog, elements: Catalog) -> Molecule:
    entry = molecules.get(catalog_entry_id)
    return Molecule(catalog_entry_id, dict(entry["composition"]))


@dataclass
class CellInstance:
    """A cell composed of organelle types (counts keyed by organelle id)."""

    cell_type_id: str
    organelles: dict[str, int] = field(default_factory=dict)

    def organelle_count(self) -> int:
        return sum(self.organelles.values())


@dataclass
class OrganismInstance:
    """An organism composed of a cell type and a cell count (order-of-magnitude
    for large organisms: a human is ~3.7e13 cells)."""

    species_id: str
    cell_type_id: str
    cell_count: float
    mass_kg: float
