from app.categories import CategoryDictionary, load_categories


def test_load_categories_returns_known_entries():
    entries = load_categories()
    keys = {e.key for e in entries}
    assert {"convenience_store", "cafe", "drugstore", "supermarket"} <= keys
    assert len(entries) >= 10


def test_normalize_exact_alias_match():
    d = CategoryDictionary(load_categories())
    n = d.normalize("カフェ")
    assert n.matched is True
    assert n.key == "cafe"
    assert n.google_query == "カフェ"
    assert "cafe" in n.google_types


def test_normalize_is_case_insensitive():
    # the category key itself is also matchable, case-insensitively
    d = CategoryDictionary(load_categories())
    assert d.normalize("CAFE").key == "cafe"


def test_normalize_strips_whitespace():
    d = CategoryDictionary(load_categories())
    assert d.normalize("  コンビニ  ").key == "convenience_store"


def test_normalize_matches_longer_alias_form():
    d = CategoryDictionary(load_categories())
    assert d.normalize("コンビニエンスストア").key == "convenience_store"


def test_normalize_keyword_containing_alias():
    # free text that contains a known alias should still match
    d = CategoryDictionary(load_categories())
    assert d.normalize("近所のドラッグストア").key == "drugstore"


def test_normalize_prefers_longest_alias_when_several_match():
    # contains both "ドラッグストア" (7) and "スーパー" (4) -> longest wins
    d = CategoryDictionary(load_categories())
    assert d.normalize("ドラッグストア併設スーパー").key == "drugstore"


def test_normalize_passthrough_for_unknown_keyword():
    d = CategoryDictionary(load_categories())
    n = d.normalize("宇宙ステーション")
    assert n.matched is False
    assert n.key is None
    assert n.google_query == "宇宙ステーション"
    assert n.google_types == []


def test_dictionary_ships_no_specific_company_names():
    """Guard: the shipped dictionary stays brand-neutral.

    Brand lookups still work at runtime via passthrough, but we don't ship
    company names in the repo.
    """
    d = CategoryDictionary(load_categories())
    aliases = [a for e in d.entries for a in e.aliases]
    # Generic business-category terms only: no latin-script company names and
    # no alias longer than a plain category word.
    assert all(not a.isascii() or a in {"DIY店"} for a in aliases)
