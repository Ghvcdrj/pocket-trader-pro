from types import SimpleNamespace
from unittest.mock import MagicMock

from wb_reviews import __main__ as cli
from wb_reviews import ai
from wb_reviews.ai import GeminiReplyWriter, ReplyWriter, build_user_message
from wb_reviews.wb_client import Review, WBClient

API_ITEM = {
    "id": "abc",
    "productValuation": 5,
    "text": "Отлично",
    "pros": "Цена",
    "cons": None,
    "userName": "Анна",
    "productDetails": {"productName": "Платье", "brandName": "Lumiere"},
}


def fake_claude(text="Спасибо, Анна!", stop_reason="end_turn"):
    client = MagicMock()
    client.beta.messages.create.return_value = SimpleNamespace(
        stop_reason=stop_reason, content=[SimpleNamespace(type="text", text=text)]
    )
    return client


def test_review_from_api():
    r = Review.from_api(API_ITEM)
    assert (r.id, r.rating, r.cons, r.product_name) == ("abc", 5, "", "Платье")


def test_client_fetches_and_answers():
    session = MagicMock()
    session.headers = {}
    session.get.return_value.json.return_value = {"data": {"feedbacks": [API_ITEM]}, "error": False}
    wb = WBClient("tok", session)
    assert [r.id for r in wb.unanswered()] == ["abc"]
    assert session.get.call_args.kwargs["params"]["isAnswered"] == "false"
    wb.answer("abc", "Спасибо")
    assert session.post.call_args.kwargs["json"] == {"id": "abc", "text": "Спасибо"}


def test_user_message_includes_details():
    msg = build_user_message(Review.from_api(API_ITEM))
    assert "Оценка: 5 из 5" in msg and "Достоинства: Цена" in msg and "Недостатки" not in msg


def test_writer_returns_text_and_handles_refusal():
    review = Review.from_api(API_ITEM)
    assert ReplyWriter("Shop", client=fake_claude()).write(review) == "Спасибо, Анна!"
    try:
        ReplyWriter("Shop", client=fake_claude(stop_reason="refusal")).write(review)
        raise AssertionError("expected error")
    except RuntimeError:
        pass


def test_cli_only_publishes_high_ratings(monkeypatch, tmp_path):
    wb = MagicMock()
    wb.unanswered.return_value = [Review.from_api(API_ITEM), Review.from_api({**API_ITEM, "id": "bad", "productValuation": 1})]
    monkeypatch.setenv("WB_TOKEN", "tok")
    monkeypatch.setattr(cli, "WBClient", lambda token: wb)
    monkeypatch.setattr(cli, "make_writer", lambda *a: SimpleNamespace(write=lambda r: "ok"))
    assert cli.main(["--send", "--out", str(tmp_path / "d.csv")]) == 0
    wb.answer.assert_called_once_with("abc", "ok")
    assert "черновик" in (tmp_path / "d.csv").read_text(encoding="utf-8-sig")


def fake_gemini(*responses):
    client = MagicMock()
    client.models.generate_content.side_effect = list(responses)
    return client


def test_gemini_writer(monkeypatch):
    monkeypatch.setenv("GEMINI_PAUSE_SEC", "0")
    client = fake_gemini(SimpleNamespace(text=" Спасибо! "))
    writer = GeminiReplyWriter("Shop", client=client)
    assert writer.write(Review.from_api(API_ITEM)) == "Спасибо!"
    config = client.models.generate_content.call_args.kwargs["config"]
    assert "Shop" in config.system_instruction


def test_gemini_retries_on_rate_limit(monkeypatch):
    from google.genai import errors

    monkeypatch.setenv("GEMINI_PAUSE_SEC", "0")
    monkeypatch.setattr(ai.time, "sleep", lambda s: None)
    limit = errors.ClientError(429, {"error": {"message": "quota"}})
    writer = GeminiReplyWriter("Shop", client=fake_gemini(limit, SimpleNamespace(text="ok")))
    assert writer.write(Review.from_api(API_ITEM)) == "ok"


def test_make_writer_picks_gemini_when_key_set(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "x")
    assert isinstance(ai.make_writer("Shop"), GeminiReplyWriter)


def test_setup_saves_key_into_env(monkeypatch, tmp_path):
    from wb_reviews import setup

    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env.example").write_text("GEMINI_API_KEY=\nWB_TOKEN=\n", encoding="utf-8")
    monkeypatch.setattr("builtins.input", lambda prompt: ' "AIza-test" ')
    assert setup.main(["ai"]) == 0
    assert setup.read_env()["GEMINI_API_KEY"] == "AIza-test"
    assert setup.read_env()["WB_TOKEN"] == ""
