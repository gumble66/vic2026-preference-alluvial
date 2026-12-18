from vic2026_preference_alluvial import (
    INDEPENDENT,
    UNKNOWN_PARTY,
    assign_parties,
    distribution_headers,
    district_name,
    extract_candidate_parties,
)

# Trimmed copies of the VEC markup (December 2026).
DISTRICT_PAGE = """
<table class="table-freeze-header-row">
  <thead><tr>
    <th class="list-item-title"><a name="candidate"> Candidate </a></th>
    <th class="list-item-title"><a name="party"> Party </a> </th>
    <th>Votes</th><th>%</th>
  </tr></thead>
  <tbody>
    <tr><td>DRAGWIDGE, Georgie</td><td></td><td>2,332</td><td>5.47%</td></tr>
    <tr><td>SEMMENS, Sonya</td><td>The Greens</td><td>9,810</td><td>23.02%</td></tr>
    <tr><td>TAYLOR, Nina</td><td>Australian Labor Party </td><td>9,000</td><td>21%</td></tr>
  </tbody>
</table>
"""

DISTRIBUTION_PAGE = """
<table class="table-freezeheads-with-zebra-striping">
  <thead><tr>
    <th class="list-item-title"></th>
    <th class="list-item-title"><a role="button">DRAGWIDGE, Georgie</a></th>
    <th class="list-item-title"><a role="button">SEMMENS, Sonya</a><hr/>
      <div><div style="font-weight: bold">The Greens</div></div></th>
    <th class="list-item-title"><a role="button">TAYLOR, Nina</a><hr/>
      <div><div>Australian Labor Party </div></div></th>
    <th class="list-item-title"><a role="button">Total</a></th>
  </tr></thead>
  <tbody><tr><td>First preference votes</td><td>2,332</td><td>9,810</td><td>9,000</td><td>21,142</td></tr></tbody>
</table>
"""


def test_district_name_strips_elected_member_and_suffix():
    assert district_name("Albert Park District Elected member: COOK, Andrew, Liberal ›") == "Albert Park"
    assert district_name("Albert Park District") == "Albert Park"
    assert district_name("Albert Park District results") == "Albert Park"


def test_extract_candidate_parties_reads_explicit_party_column():
    parties = extract_candidate_parties(DISTRICT_PAGE)
    assert parties == {
        "DRAGWIDGE, Georgie": INDEPENDENT,
        "SEMMENS, Sonya": "The Greens",
        "TAYLOR, Nina": "Australian Labor Party",
    }


def test_distribution_headers_split_name_and_party():
    assert distribution_headers(DISTRIBUTION_PAGE) == [
        ("DRAGWIDGE, Georgie", ""),
        ("SEMMENS, Sonya", "The Greens"),
        ("TAYLOR, Nina", "Australian Labor Party"),
    ]


def test_assign_parties_joins_and_flags_unmatched():
    headers = distribution_headers(DISTRIBUTION_PAGE) + [("NOBODY, Known", "")]
    candidates, warnings = assign_parties("Albert Park", headers, extract_candidate_parties(DISTRICT_PAGE))
    assert candidates["SEMMENS, Sonya"]["group"] == "greens"
    assert candidates["TAYLOR, Nina"]["group"] == "labor"
    assert candidates["DRAGWIDGE, Georgie"]["party"] == INDEPENDENT
    assert candidates["NOBODY, Known"]["party"] == UNKNOWN_PARTY
    assert warnings == ["Albert Park: NOBODY, Known not found in the district page's Candidate/Party table"]
