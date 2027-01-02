"""Speech: the text rules always, the models when they are there (slow)."""

import io
import wave

import numpy as np
import pytest

from luft import home
from luft.voice import Voice, _resample
from luft.voice.speech_text import for_speech, from_speech
from luft.voice.tts import VOICES


@pytest.mark.parametrize(("written", "said"), [
    ("Nf3", "Knight f three"),
    ("Qxd5+", "Queen takes d five, check"),
    ("Put it on a8.", "Put it on A eight."),
    ("O-O", "Castles"),
    ("Qh7#", "Queen h seven, checkmate"),
    ("You are 800.", "You are eight hundred."),
    ("1-0, then 2-1", "one nil, then two one"),
    ("12...Nf6 was fine", "Knight f six was fine"),
    ("The a-file is open", "The A file is open"),
])
def test_for_speech(written, said):
    assert for_speech(written) == said


@pytest.mark.parametrize(("heard", "meant"), [
    ("night f three", "knight f3"),
    ("rock d one", "rook d1"),
    ("queen takes e five", "queen takes e5"),
    ("see six", "c6"),
    ("check mate", "checkmate"),
    ("Rook A1 to D1.", "Rook a1 to d1."),
    ("Knight B to D2.", "Knight b to d2."),
    ("before to attack the night", "b4 to attack the knight"),
])
def test_from_speech_repairs_chess(heard, meant):
    assert from_speech(heard).lower() == meant.lower()


@pytest.mark.parametrize("english", [
    "I slept badly last night.", "I see six problems with that.", "We listened to a rock concert.", "It was a two hour game.",
    "I want to go to bed.", "He takes a free lunch.", "I have a one track mind.",
])
def test_from_speech_leaves_english_alone(english):
    assert from_speech(english) == english


def test_everyone_at_the_club_has_their_own_voice():
    from luft.opponents.roster import EVERYONE

    assert set(VOICES) == {"maren", *EVERYONE}
    assert len({(v.blend, v.speed) for v in VOICES.values()}) == len(VOICES)


async def test_without_models_the_app_stays_in_text(tmp_path, monkeypatch):
    monkeypatch.setattr(home, "MODELS", tmp_path)
    voice = Voice()
    assert not voice.ready
    assert voice.status()["speak"]["missing"] and voice.status()["speak"]["why"]
    assert await voice.hear(bytes(32000), 16000) == ""
    with pytest.raises(RuntimeError):
        await voice.clip("Hello.")


def test_resample_keeps_length_in_time():
    assert len(_resample(bytes(96000), 48000)) == 32000


# ------------------------------------------------------------------------------------------------------ with the models


@pytest.fixture(scope="module")
def voice():
    v = Voice(warm=False)
    if not (v.ready and v.status()["listen"]["ready"]):
        pytest.skip("speech models are not downloaded (`python -m luft --setup`)")
    return v


def pcm_of(wav: bytes) -> tuple[bytes, int]:
    with wave.open(io.BytesIO(wav)) as w:
        return w.readframes(w.getnframes()), w.getframerate()


@pytest.mark.slow
@pytest.mark.parametrize(("sentence", "must_hear"), [
    ("Your rook on a8 has not moved.", ["rook", "a8"]),
    ("Put the bishop on e5 and look at the pawn on h7.", ["bishop", "e5", "pawn", "h7"]),
    ("The queen takes d5, and then the king goes to g1.", ["queen", "d5", "king", "g1"]),
])
async def test_maren_is_understood(voice, sentence, must_hear, tmp_path, monkeypatch):
    monkeypatch.setattr(home, "HOME", tmp_path)
    audio, kind = await voice.clip(sentence)
    assert kind == "audio/wav"
    heard = (await voice.hear(*pcm_of(audio))).lower()
    assert [w for w in must_hear if w not in heard] == [], heard


@pytest.mark.slow
async def test_silence_and_noise_are_not_words(voice):
    rng = np.random.default_rng(1)
    for audio in (np.zeros(32000), rng.normal(0, 300, 48000), rng.normal(0, 3000, 48000)):
        assert await voice.hear(audio.astype("<i2").tobytes(), 16000) == ""
