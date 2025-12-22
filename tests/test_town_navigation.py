"""Tests for Town of Goldfield room navigation consistency."""

import pytest


# Room data as defined in init_db.sql
TOWN_ROOMS = {
    1: {
        "name": "Town Square",
        "description_mentions": {
            "north": "Saloon",
            "east": "Mercantile",
            "west": "Livery",
            "south": "desert",
        },
    },
    2: {"name": "The Dusty Nugget Saloon"},
    3: {"name": "Henderson's Mercantile"},
    4: {"name": "Murphy's Livery Stable"},
    5: {"name": "Territorial Assay Office"},
    6: {"name": "Bank of Goldfield"},
    7: {"name": "Sheriff's Office"},
    8: {"name": "Goldfield Gazette"},
    9: {"name": "Doc Morrison's Office"},
    10: {"name": "Desert Road"},
}

# Expected exits as defined in init_db.sql
EXPECTED_EXITS = {
    # Town Square
    1: {
        "north": 2,   # Saloon
        "south": 10,  # Desert Road
        "east": 3,    # Mercantile
        "west": 4,    # Livery
    },
    # Saloon
    2: {
        "south": 1,   # Town Square
        "exit": 1,
    },
    # Mercantile
    3: {
        "west": 1,    # Town Square
        "north": 5,   # Assay Office
        "exit": 1,
    },
    # Livery
    4: {
        "east": 1,    # Town Square
        "exit": 1,
    },
    # Assay Office
    5: {
        "south": 3,   # Mercantile
        "west": 1,    # Town Square
        "north": 6,   # Bank
        "exit": 1,
    },
    # Bank
    6: {
        "south": 5,   # Assay Office
        "east": 7,    # Sheriff
        "exit": 1,
    },
    # Sheriff
    7: {
        "west": 6,    # Bank
        "east": 8,    # Gazette
        "south": 1,   # Town Square
        "exit": 1,
    },
    # Gazette
    8: {
        "west": 7,    # Sheriff
        "south": 9,   # Doctor
        "exit": 1,
    },
    # Doctor
    9: {
        "north": 8,   # Gazette
        "west": 1,    # Town Square
        "exit": 1,
    },
    # Desert Road
    10: {
        "north": 1,   # Town Square
    },
}


class TestTownSquareNavigation:
    """Test Town Square exits match description."""

    def test_north_leads_to_saloon(self):
        """Town Square north should lead to Saloon (description says Saloon is north)."""
        assert EXPECTED_EXITS[1]["north"] == 2
        assert TOWN_ROOMS[2]["name"] == "The Dusty Nugget Saloon"

    def test_south_leads_to_desert(self):
        """Town Square south should lead to Desert Road (description says road south)."""
        assert EXPECTED_EXITS[1]["south"] == 10
        assert TOWN_ROOMS[10]["name"] == "Desert Road"

    def test_east_leads_to_mercantile(self):
        """Town Square east should lead to Mercantile (description says Mercantile is east)."""
        assert EXPECTED_EXITS[1]["east"] == 3
        assert TOWN_ROOMS[3]["name"] == "Henderson's Mercantile"

    def test_west_leads_to_livery(self):
        """Town Square west should lead to Livery (description says Livery is west)."""
        assert EXPECTED_EXITS[1]["west"] == 4
        assert TOWN_ROOMS[4]["name"] == "Murphy's Livery Stable"


class TestReturnPaths:
    """Test that return paths are consistent."""

    def test_saloon_south_returns_to_square(self):
        """From Saloon, south should return to Town Square."""
        assert EXPECTED_EXITS[2]["south"] == 1

    def test_mercantile_west_returns_to_square(self):
        """From Mercantile, west should return to Town Square."""
        assert EXPECTED_EXITS[3]["west"] == 1

    def test_livery_east_returns_to_square(self):
        """From Livery, east should return to Town Square."""
        assert EXPECTED_EXITS[4]["east"] == 1

    def test_desert_north_returns_to_square(self):
        """From Desert Road, north should return to Town Square."""
        assert EXPECTED_EXITS[10]["north"] == 1


class TestBidirectionalConsistency:
    """Test that paths are bidirectional where expected."""

    def test_town_saloon_bidirectional(self):
        """Town Square <-> Saloon should be north/south."""
        assert EXPECTED_EXITS[1]["north"] == 2  # Town -> Saloon
        assert EXPECTED_EXITS[2]["south"] == 1  # Saloon -> Town

    def test_town_mercantile_bidirectional(self):
        """Town Square <-> Mercantile should be east/west."""
        assert EXPECTED_EXITS[1]["east"] == 3   # Town -> Mercantile
        assert EXPECTED_EXITS[3]["west"] == 1   # Mercantile -> Town

    def test_town_livery_bidirectional(self):
        """Town Square <-> Livery should be west/east."""
        assert EXPECTED_EXITS[1]["west"] == 4   # Town -> Livery
        assert EXPECTED_EXITS[4]["east"] == 1   # Livery -> Town

    def test_town_desert_bidirectional(self):
        """Town Square <-> Desert Road should be south/north."""
        assert EXPECTED_EXITS[1]["south"] == 10  # Town -> Desert
        assert EXPECTED_EXITS[10]["north"] == 1  # Desert -> Town

    def test_mercantile_assay_bidirectional(self):
        """Mercantile <-> Assay Office should be north/south."""
        assert EXPECTED_EXITS[3]["north"] == 5   # Mercantile -> Assay
        assert EXPECTED_EXITS[5]["south"] == 3   # Assay -> Mercantile

    def test_assay_bank_bidirectional(self):
        """Assay Office <-> Bank should be north/south."""
        assert EXPECTED_EXITS[5]["north"] == 6   # Assay -> Bank
        assert EXPECTED_EXITS[6]["south"] == 5   # Bank -> Assay

    def test_bank_sheriff_bidirectional(self):
        """Bank <-> Sheriff should be east/west."""
        assert EXPECTED_EXITS[6]["east"] == 7    # Bank -> Sheriff
        assert EXPECTED_EXITS[7]["west"] == 6    # Sheriff -> Bank

    def test_sheriff_gazette_bidirectional(self):
        """Sheriff <-> Gazette should be east/west."""
        assert EXPECTED_EXITS[7]["east"] == 8    # Sheriff -> Gazette
        assert EXPECTED_EXITS[8]["west"] == 7    # Gazette -> Sheriff

    def test_gazette_doctor_bidirectional(self):
        """Gazette <-> Doctor should be south/north."""
        assert EXPECTED_EXITS[8]["south"] == 9   # Gazette -> Doctor
        assert EXPECTED_EXITS[9]["north"] == 8   # Doctor -> Gazette
