import pytest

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


HAND = ["KD", "2S", "AH", "10C", "AS", "2D", "KS"]


def test_sort_by_suit_order_spades_hearts_clubs_diamonds() -> None:
    assert cards.sort_hand(HAND, "suit") == [
        "2S", "KS", "AS", "AH", "10C", "2D", "KD"
    ]  # fmt: skip


def test_sort_by_suit_ace_low() -> None:
    assert cards.sort_hand(HAND, "suit", ace_high=False) == [
        "AS", "2S", "KS", "AH", "10C", "2D", "KD"
    ]  # fmt: skip


def test_sort_by_suit_descending_reverses_whole_order() -> None:
    asc = cards.sort_hand(HAND, "suit")
    assert cards.sort_hand(HAND, "suit", descending=True) == asc[::-1]


def test_sort_by_rank_with_suit_tiebreak() -> None:
    assert cards.sort_hand(HAND, "rank") == [
        "2S", "2D", "10C", "KS", "KD", "AS", "AH"
    ]  # fmt: skip


def test_sort_by_rank_ace_low_and_descending() -> None:
    assert cards.sort_hand(HAND, "rank", ace_high=False) == [
        "AS", "AH", "2S", "2D", "10C", "KS", "KD"
    ]  # fmt: skip
    assert cards.sort_hand(HAND, "rank", descending=True, ace_high=False) == [
        "KD", "KS", "10C", "2D", "2S", "AH", "AS"
    ]  # fmt: skip


@pytest.mark.parametrize("by", ["suit", "rank"])
@pytest.mark.parametrize("descending", [False, True])
@pytest.mark.parametrize("ace_high", [False, True])
def test_sort_keeps_same_cards_and_input_untouched(
    by: str, descending: bool, ace_high: bool
) -> None:
    deck = cards.make_deck()
    original = list(HAND)
    result = cards.sort_hand(deck[::-1], by, descending, ace_high)
    assert sorted(result) == sorted(deck)
    cards.sort_hand(original, by, descending, ace_high)
    assert original == HAND


def test_sort_rejects_unknown_key() -> None:
    with pytest.raises(ValueError):
        cards.sort_hand(HAND, "color")
