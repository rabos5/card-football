from app import cards


def test_deck_has_52_unique_cards() -> None:
    deck = cards.make_deck()
    assert len(deck) == 52
    assert len(set(deck)) == 52
    assert "AS" in deck and "10H" in deck and "KD" in deck


def test_make_deck_fixed_order() -> None:
    assert cards.make_deck() == cards.make_deck()


def test_shuffle_returns_copy_and_uses_injected_function() -> None:
    original = ["AS", "2S", "3S"]
    result = cards.shuffle(original, lambda items: items.reverse())
    assert result == ["3S", "2S", "AS"]
    assert original == ["AS", "2S", "3S"]


def test_default_shuffle_keeps_cards() -> None:
    deck = cards.make_deck()
    assert sorted(cards.shuffle(deck)) == sorted(deck)


def test_card_label() -> None:
    assert cards.card_label("AS") == "Ace of Spades"
    assert cards.card_label("10H") == "10 of Hearts"
    assert cards.card_label("KD") == "King of Diamonds"
    assert cards.card_label("QC") == "Queen of Clubs"
