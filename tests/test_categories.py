from app.categories import CategoryDictionary, load_categories


def test_load_categories_returns_known_entries():
    entries = load_categories()
    keys = {e.key for e in entries}
    assert {"kumon", "pachinko", "convenience_store", "drugstore"} <= keys
    assert len(entries) >= 10


def test_normalize_exact_alias_match():
    d = CategoryDictionary(load_categories())
    n = d.normalize("くもん")
    assert n.matched is True
    assert n.key == "kumon"
    assert n.google_query == "公文式 教室"
    assert "school" in n.google_types


def test_normalize_is_case_insensitive():
    d = CategoryDictionary(load_categories())
    n = d.normalize("kumon")
    assert n.key == "kumon"


def test_normalize_strips_whitespace():
    d = CategoryDictionary(load_categories())
    n = d.normalize("  パチンコ  ")
    assert n.key == "pachinko"


def test_normalize_partial_brand_alias():
    # "セブンイレブン" is an alias of convenience_store
    d = CategoryDictionary(load_categories())
    n = d.normalize("セブンイレブン")
    assert n.key == "convenience_store"


def test_normalize_keyword_containing_alias():
    # free text that contains a known alias should still match
    d = CategoryDictionary(load_categories())
    n = d.normalize("近所のドラッグストア")
    assert n.key == "drugstore"


def test_normalize_passthrough_for_unknown_keyword():
    d = CategoryDictionary(load_categories())
    n = d.normalize("宇宙ステーション")
    assert n.matched is False
    assert n.key is None
    assert n.google_query == "宇宙ステーション"
    assert n.google_types == []


def test_normalize_prefers_longest_alias_match():
    # "セブンイレブン" (conv) should not be shadowed by a shorter unrelated alias
    d = CategoryDictionary(load_categories())
    n = d.normalize("マツモトキヨシ")
    assert n.key == "drugstore"
