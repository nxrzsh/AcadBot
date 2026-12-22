from app.rag.answer import DEFAULT_NO_ANSWER_REPLY, NO_ANSWER, check_reply
from app.rag.retrieve import Passage


def passages(n=2):
    return [Passage(chunk_id=i, document_id=i, title=f"Doc {i}", page=i, text="x", similarity=0.9) for i in range(1, n + 1)]


def test_citations_that_match_a_passage_become_sources_in_order():
    checked = check_reply("Open at nine [2]. Closed Sunday [1] [2].", passages())
    assert checked.reply == "Open at nine [2]. Closed Sunday [1] [2]."
    assert [(s.n, s.title, s.page) for s in checked.sources] == [(1, "Doc 1", 1), (2, "Doc 2", 2)]
    assert checked.unanswered is False


def test_citing_a_passage_that_does_not_exist_is_removed_and_not_listed():
    checked = check_reply("Open at nine [9] and also [0] [1].", passages())
    assert "[9]" not in checked.reply and "[0]" not in checked.reply and "[1]" in checked.reply
    assert [s.n for s in checked.sources] == [1]


def test_no_citation_means_no_sources():
    assert check_reply("Fees are due in January.", passages()).sources == []
    assert check_reply("Fees are due in January [1].", []).sources == [] and "[1]" not in check_reply("Fees [1].", []).reply


def test_the_no_answer_marker_is_removed_and_the_question_counts_as_unanswered():
    checked = check_reply(f"{NO_ANSWER} I do not have that information. Please ask the office.", passages())
    assert checked.unanswered is True and NO_ANSWER not in checked.reply
    assert checked.reply == "I do not have that information. Please ask the office."


def test_the_marker_is_found_anywhere_and_sources_are_dropped_with_it():
    checked = check_reply(f"I am not sure [1]. {NO_ANSWER}", passages())
    assert checked.unanswered is True and NO_ANSWER not in checked.reply and checked.sources == []


def test_a_reply_that_is_only_the_marker_gets_a_plain_default():
    checked = check_reply(NO_ANSWER, passages())
    assert checked.reply == DEFAULT_NO_ANSWER_REPLY and checked.unanswered is True


def test_other_square_brackets_are_left_alone():
    assert check_reply("Use form [A] and see [Note].", passages()).reply == "Use form [A] and see [Note]."
