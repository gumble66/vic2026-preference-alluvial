from vic2026_preference_alluvial import candidate_lookup, clean_text, numeric, party_group


def test_party_group_majors_and_other():
    assert party_group("Australian Labor Party") == "labor"
    assert party_group("Liberal") == "liberal"
    assert party_group("The Nationals") == "nationals"
    assert party_group("The Greens") == "greens"
    assert party_group("One Nation Victoria") == "other"
    assert party_group("") == "other"


def test_party_group_does_not_match_lookalike_parties():
    assert party_group("Labour DLP") == "other"
    assert party_group("Libertarian (formerly Liberal Democrats)") == "other"
    assert party_group("One Nation Victoria") == "other"
    assert party_group("Australian Labor Party ") == "labor"


def test_numeric_handles_commas_and_blanks():
    assert numeric("12,345") == 12345
    assert numeric("Excluded") == 0
    assert numeric(None) == 0


def test_clean_text_drops_pandas_placeholders():
    assert clean_text("Unnamed: 3_level_1") == ""
    assert clean_text("  SMITH,\n Jo ") == "SMITH, Jo"


def test_candidate_lookup_normalises_names():
    candidates = {"SMITH, Jo": {}, "JONES, Al": {}}
    assert candidate_lookup("Smith Jo", candidates) == "SMITH, Jo"
