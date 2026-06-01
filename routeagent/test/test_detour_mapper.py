"""
Unit tests for DetourMapper — the pure mapping from coarse detour class to
numeric detour budget.

Requirements: R2.3
Design reference: Components and Interfaces / DetourMapper
"""

import pytest

from conversation.detour_mapper import map_detour


class TestDetourMapper:
    """Each coarse class maps to its expected budget."""

    def test_quick_maps_to_ten_percent(self):
        assert map_detour("quick") == 0.10

    def test_some_maps_to_twenty_five_percent(self):
        assert map_detour("some") == 0.25

    def test_lots_maps_to_sixty_percent(self):
        assert map_detour("lots") == 0.60

    def test_unknown_maps_to_none(self):
        """'unknown' signals the base agent should use its own default."""
        assert map_detour("unknown") is None

    def test_invalid_input_raises_value_error(self):
        """An unrecognised class is a programming error and should raise."""
        with pytest.raises(ValueError, match="Invalid detour class"):
            map_detour("invalid")  # type: ignore[arg-type]

    def test_empty_string_raises_value_error(self):
        with pytest.raises(ValueError, match="Invalid detour class"):
            map_detour("")  # type: ignore[arg-type]
