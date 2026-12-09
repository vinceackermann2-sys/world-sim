"""world-sim: a hierarchical, true-to-physics simulator of the real world.

Levels: fields/particles -> nuclei -> atoms -> molecules -> materials ->
cells -> organisms -> planets -> stars -> galaxies.
See docs/ARCHITECTURE.md for the design and its stated limits.
"""

from .catalog import Catalog, load_catalog, load_catalogs
from .model import (
    Atom, CellInstance, Molecule, OrganismInstance, build_antihydrogen,
    build_atom, build_isotope_atom, build_molecule, molar_mass_g_per_mol,
)
from .world import World, diffuse_1d

__all__ = [
    "Catalog",
    "load_catalog",
    "load_catalogs",
    "World",
    "diffuse_1d",
    "Atom",
    "Molecule",
    "CellInstance",
    "OrganismInstance",
    "build_atom",
    "build_antihydrogen",
    "build_isotope_atom",
    "build_molecule",
    "molar_mass_g_per_mol",
]
