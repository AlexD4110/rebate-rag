from rebate_rag.retrieve.fusion import reciprocal_rank_fusion


def test_an_item_both_lists_like_beats_one_list_favorite() -> None:
    fused = reciprocal_rank_fusion([["a", "b", "c"], ["d", "b", "a"]], k=60)
    assert [item for item, _ in fused] == ["a", "b", "d", "c"]


def test_no_rankings_give_nothing() -> None:
    assert reciprocal_rank_fusion([[], []], k=60) == []
