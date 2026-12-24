"""The AI that looks at plant photos, behind one small interface.

The rest of the app only uses provider().suggest(). Another AI, such as a local one, needs a class
with the same method. Every call costs money, so call it only when the person asks for a check.
"""

import base64
import logging
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from . import config

log = logging.getLogger(__name__)
# Their debug lines would hold whole photos.
for _name in ("anthropic", "httpx2", "httpcore2"):
    logging.getLogger(_name).setLevel(logging.WARNING)

TIMEOUT = 90  # seconds for one try; there is one more try after a dropped connection
Risk = Literal["none", "mild", "serious", "unknown"]


class Unavailable(Exception):
    """The check couldn't be done. The message is shown to the user."""


class Lookalike(BaseModel):
    name: str
    difference: str = Field(description="One short sentence: what to look at to tell the two apart.")


class Profile(BaseModel):
    light: str
    water: str
    humidity: str
    temperature: str = Field(description="In degrees Celsius.")
    soil: str
    feeding: str
    repotting: str
    pruning: str
    water_days: int = Field(description="Usual days between waterings.")
    feed_days: int = Field(description="Usual days between feedings in the growing season. 0 if it isn't fed.")
    repot_days: int = Field(description="Usual days between repottings. 0 if it isn't repotted.")


class Suggestion(BaseModel):
    recognised: bool = Field(description="False when you can't name at least the genus.")
    confidence: Literal["high", "medium", "low"]
    common_name: str = Field(description="The usual English name. Empty when not recognised.")
    scientific_name: str = Field(description="The Latin name. Empty when not recognised.")
    reason: str = Field(description="One short sentence: what in the photos points to this plant.")
    lookalike: Lookalike | None = Field(description="Only when a mix-up is likely, or matters for care or pets.")
    better_photo: str | None = Field(
        description="One short sentence: which photo would settle it. Null when confidence is high."
    )
    risk_cats: Risk
    risk_dogs: Risk
    profile: Profile | None = Field(description="Null when not recognised.")


SYSTEM = """\
You help a household keep a list of its plants. From the photos of one plant, say what it is, how \
risky it is for a cat and for a dog, and what care it needs. The owner isn't a plant expert and \
reads your answer on a phone: use plain English and short sentences. They check your answer before \
it is saved.

What it is:
- Never guess to be helpful. Use high confidence only when the photos clearly show features that \
settle the species. If you can only tell the genus, name the genus and use medium or low.
- If the photos are too blurry, dark or far away, or show no plant, say it isn't recognised and ask \
for the photo that would help, such as a close-up of a leaf in daylight.
- If the photos show different plants, go by the one in most of them and say so in the reason.

Pets:
- Judge cats and dogs separately, for chewing or eating any part of the plant. none: not known to be \
toxic. mild: usually a mild upset. serious: can cause serious illness. unknown: you don't know.
- When only the genus is sure, or good sources disagree, give the higher risk.

Care:
- One short, practical sentence for each subject, for this plant where it stands.
- The days are averages over the year for a plant in a pot in a normal home. For watering, lean \
towards too long: most house plants die from too much water. Feeding and repotting only happen in \
the growing season.
- Don't mention pets in the care advice.
"""


def _where(place: dict | None) -> str:
    if not place:
        return "Where it stands isn't filled in yet."
    if place["kind"] == "bed":
        return "It grows outside, in a garden bed."
    window = {None: "", "none": " The room has no window."}.get(
        place["window"], f" The window faces {(place['window'] or '').upper()}, on the northern half of the world."
    )
    return f"It stands indoors.{window}"


class Claude:
    """Claude through Anthropic's API: https://platform.claude.com/docs/en/build-with-claude/vision"""

    def __init__(self, key: str, model: str):
        self.key, self.model = key, model

    def suggest(self, photos: list[bytes], known: str, place: dict | None) -> Suggestion:
        """photos: cleaned JPEGs. known: what the owner says it is, or empty."""
        if not self.key:
            raise Unavailable(
                "Photo checks need a Claude API key, and there isn't one yet. It goes in the settings of the Plants "
                "app in Home Assistant, under Configuration. Everything else works without it."
            )
        # A key with a stray character can't be sent, and the error for it would hold the key.
        if not self.key.isascii() or not self.key.isprintable() or " " in self.key:
            raise Unavailable(BAD_KEY)

        content = []
        for n, photo in enumerate(photos, 1):
            data = base64.standard_b64encode(photo).decode()
            content.append({"type": "text", "text": f"Photo {n}:"})
            content.append(
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}}
            )
        ask = _where(place)
        if known:
            ask += (
                f"\nThe owner says this plant is: {known}\nTake that as the answer and give the pet risks and care "
                "for it. If the photos clearly show something else, say so in the reason."
            )
        content.append({"type": "text", "text": ask})
        return self._ask(content)

    def _ask(self, content: list) -> Suggestion:
        import anthropic  # here, because loading it takes a while on a Raspberry Pi

        client = anthropic.Anthropic(
            api_key=self.key, base_url="https://api.anthropic.com", timeout=TIMEOUT, max_retries=1
        )
        try:
            answer = client.messages.parse(
                model=self.model,
                max_tokens=16000,
                system=SYSTEM,
                messages=[{"role": "user", "content": content}],
                output_format=Suggestion,
            )
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            _log(exc)
            raise Unavailable(BAD_KEY) from None
        except (anthropic.EnforcedSpendLimitReachedError, anthropic.PaymentRequiredError) as exc:
            _log(exc)
            raise Unavailable(NO_CREDIT) from None
        except anthropic.NotFoundError as exc:
            _log(exc)
            raise Unavailable(
                "The Claude model in the app's settings isn't available. Empty that setting to use the usual one."
            ) from None
        except anthropic.RateLimitError as exc:
            _log(exc)
            raise Unavailable("Too many checks at once. Wait a minute, then try again.") from None
        except anthropic.BadRequestError as exc:
            # Also what comes back when the account has no credit left or reached its own limit.
            _log(exc)
            raise Unavailable(NO_CREDIT) from None
        except anthropic.APITimeoutError as exc:
            _log(exc)
            raise Unavailable("Claude took too long to answer. Try again in a moment.") from None
        except anthropic.APIConnectionError as exc:
            _log(exc)
            raise Unavailable("Can't reach Claude. Check the internet connection, then try again.") from None
        except anthropic.APIError as exc:
            _log(exc)
            raise Unavailable("Claude can't answer right now. Try again in a few minutes.") from None
        except ValidationError:
            log.warning("The photo check came back incomplete")
            raise Unavailable(NO_ANSWER) from None
        log.info(
            "Photo check done: %s, %s tokens in, %s out",
            answer.stop_reason, answer.usage.input_tokens, answer.usage.output_tokens,
        )  # fmt: skip
        if answer.stop_reason != "end_turn" or answer.parsed_output is None:
            raise Unavailable(NO_ANSWER)
        return answer.parsed_output


BAD_KEY = (
    "The Claude API key doesn't work. It may be mistyped or expired. A new one goes in the settings of the Plants "
    "app in Home Assistant, under Configuration."
)
NO_CREDIT = (
    "Claude didn't accept this check. The Claude account may be out of credit or at its spending limit. The app's "
    "log says more."
)
NO_ANSWER = "Claude didn't give a usable answer this time. Try again, or use another photo."


def _log(exc) -> None:
    """What went wrong, for the log. A refused key gets no details, so no part of it can end up there."""
    status = getattr(exc, "status_code", None)
    detail = f"{status} ({getattr(exc, 'request_id', None)})" if status else ""
    if status and status not in (401, 403):
        detail += f" {exc.message}"
    log.warning("Photo check failed: %s %s", type(exc).__name__, detail)


def provider() -> Claude:
    return Claude(config.CLAUDE_API_KEY, config.CLAUDE_MODEL)
