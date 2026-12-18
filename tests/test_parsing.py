import itertools

from vic2026_preference_alluvial import candidate_lookup, clean_text, numeric, party_group


def test_party_group_majors_and_other():
    assert party_group("Australian Labor Party") == "labor"
    assert party_group("Liberal") == "liberal"
    assert party_group("The Nationals") == "nationals"
    assert party_group("The Greens") == "greens"
    assert party_group("One Nation Victoria") == "one_nation"
    assert party_group("Family First") == "other"
    assert party_group("") == "other"


def test_party_group_does_not_match_lookalike_parties():
    assert party_group("Labour DLP") == "other"
    assert party_group("Libertarian (formerly Liberal Democrats)") == "other"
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


def test_stacked_node_centres_never_overlap():
    from vic2026_preference_alluvial import stacked_node_centres

    height, pad = 500.0, 12.0
    columns = [
        [5967, 13754, 690, 463, 2815, 4534, 981, 11376],
        [6031, 4681, 13851, 11431, 776, 2913, 997],
        [23025, 17555],
    ]
    scale = min((height - (len(c) - 1) * pad) / sum(c) for c in columns)
    for column, centres in zip(columns, stacked_node_centres(columns, height=height, pad=pad)):
        spans = [((y * height) - v * scale / 2, (y * height) + v * scale / 2) for v, y in zip(column, centres)]
        assert spans[0][0] >= -0.5 and spans[-1][1] <= height + 0.5
        for (_, upper_end), (lower_start, _) in itertools.pairwise(spans):
            assert lower_start - upper_end >= pad - 0.01
