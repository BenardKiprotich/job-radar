from job_radar.modules.hunt.learning import BOOST, PENALTY, Taste, similar, title_words


def test_noise_words_are_ignored() -> None:
    assert title_words("Senior Java Developer") == {"java", "developer"}


def test_two_shared_words_are_similar() -> None:
    assert similar(title_words("Java Backend Engineer"), title_words("Backend Engineer, Payments"))


def test_one_shared_word_is_not_similar() -> None:
    assert not similar(title_words("Java Developer"), title_words("Sales Developer"))


def test_identical_single_word_titles_are_similar() -> None:
    assert similar(title_words("Senior Accountant"), title_words("Accountant"))


def test_ruled_out_penalises_and_explains() -> None:
    taste = Taste(ruled_out=["Frontend React Developer"], liked=[])
    delta, reasons = taste.adjust("React Frontend Engineer")
    assert delta == -PENALTY
    assert "ruled out" in reasons[0]


def test_liked_boosts() -> None:
    taste = Taste(ruled_out=[], liked=["Integration Engineer"])
    assert taste.adjust("Integration Engineer (APIs)")[0] == BOOST


def test_unrelated_title_is_untouched() -> None:
    taste = Taste(ruled_out=["Frontend React Developer"], liked=["Integration Engineer"])
    assert taste.adjust("Credit Risk Analyst") == (0, [])
