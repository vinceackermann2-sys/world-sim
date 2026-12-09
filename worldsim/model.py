"""Hierarchical composition: particles -> atoms -> molecules -> cells -> organisms.

Each level is built from the level below, and derived quantities (charge,
mass) are computed from constituents and any evaluated binding correction.
The neutral isotope builder uses AME2020/NUBASE2020 atomic masses.
"""

from dataclasses import dataclass, field

from .catalog import Catalog
from .constants import ELECTRON_MASS_U, NEUTRON_MASS_U, PROTON_MASS_U

ANTIPARTICLE_PROTON_MASS_U = PROTON_MASS_U  # antiproton mass = proton mass (CPT)


@dataclass
class Atom:
    """An atom (or ion) specified by its constituent counts.

    ``binding_energy_u`` is the mass equivalent of the total binding
    correction. The sum of free nucleons and electrons overcounts the mass
    of a carbon-12 atom by about 0.099 u. With no correction, the mass is
    marked as the free-constituent sum.
    """

    element_id: str
    protons: int
    neutrons: int
    electrons: int
    binding_energy_u: float = 0.0
    antimatter: bool = False  # counts are magnitudes; antimatter flips charge sign (CPT: same masses)
    isotope_id: str | None = None
    mass_estimated: bool = False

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


def build_isotope_atom(isotopes: Catalog, isotope_id: str, *, antimatter: bool = False) -> Atom:
    """Use a nuclide's evaluated neutral atomic mass and constituent counts.

    The correction includes nuclear and electronic binding. The neutral
    antiatom uses the corresponding atom's evaluated mass by CPT symmetry.
    The record's estimate flag remains available on the resulting Atom.
    """
    entry = isotopes.get(isotope_id)
    protons = entry["Z"]
    mass_u = entry.get("atomic_mass_u")
    if protons == 0 or mass_u is None or not entry.get("element"):
        raise ValueError(f"{isotope_id!r} has no evaluated neutral atom mass")
    atom = Atom(
        element_id=entry["element"].lower(),
        protons=protons,
        neutrons=entry["N"],
        electrons=protons,
        antimatter=antimatter,
        isotope_id=isotope_id,
        mass_estimated=bool(entry.get("mass_estimated")),
    )
    atom.binding_energy_u = atom.mass_u_naive - mass_u
    return atom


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
