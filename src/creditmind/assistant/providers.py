"""Who writes the answer: a stand-in that stays on this computer, or Google's Gemini."""
import json
import urllib.error
import urllib.request

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
DEFAULT_MODEL = "gemini-3.8-flash"
BACKUP_MODELS = ("gemini-3.6-flash", "gemini-3.5-flash-lite")  # tried when the first is busy


class AssistantError(Exception):
    """No answer. The message is safe to show."""


class Preview:
    """For trying the screens: repeats the fact sheet, so you can see what would be sent."""
    mode = model = "preview"

    def answer(self, instructions: str, facts: str, question: str) -> tuple[str, str]:
        """(answer, model that wrote it)"""
        return ("Preview mode: no AI was used and nothing left this computer. "
                "These are the facts an answer would be written from:\n\n" + facts), self.model


class Gemini:
    mode = "gemini"

    def __init__(self, key: str, model: str = DEFAULT_MODEL, open_url=urllib.request.urlopen):
        self.key = key
        self.model = model
        self.open_url = open_url

    def answer(self, instructions: str, facts: str, question: str) -> tuple[str, str]:
        body = {"systemInstruction": {"parts": [{"text": f"{instructions}\n\nFacts:\n{facts}"}]},
                "contents": [{"role": "user", "parts": [{"text": question}]}],
                "generationConfig": {"maxOutputTokens": 2000, "thinkingConfig": {"thinkingLevel": "LOW"}}}
        reply, model = self._send(json.dumps(body).encode())
        candidate = (reply.get("candidates") or [{}])[0]
        text = "".join(part.get("text", "") for part in candidate.get("content", {}).get("parts", [])
                       if not part.get("thought")).strip()
        reason = candidate.get("finishReason")
        if not text or reason not in (None, "STOP", "MAX_TOKENS"):
            raise AssistantError("The assistant could not answer that. Try asking differently.")
        return text + (" (answer cut short)" if reason == "MAX_TOKENS" else ""), model

    def _send(self, body: bytes) -> tuple[dict, str]:
        """The first model that answers. A wrong key fails at once; a busy model passes to the next."""
        for model in dict.fromkeys((self.model, *BACKUP_MODELS)):
            # the key goes in a header: addresses end up in logs
            request = urllib.request.Request(GEMINI_URL.format(model=model), body,
                                             {"Content-Type": "application/json", "x-goog-api-key": self.key})
            try:
                with self.open_url(request, timeout=20) as response:
                    return json.load(response), model
            except urllib.error.HTTPError as error:
                if error.code not in (429, 500, 503, 504):
                    raise AssistantError(f"Gemini refused the request (HTTP {error.code}). "
                                         "Check the key and model name.")
                problem = ("The assistant has reached Google's limit. Try again later." if error.code == 429
                           else "Google's assistant is busy. Try again in a minute.")
            except (OSError, ValueError):
                problem = "Could not reach the assistant. Try again."
        raise AssistantError(problem)


def load_assistant(env):
    """None when switched off."""
    mode = env.get("CREDITMIND_ASSISTANT", "off").strip().lower()
    if mode == "off":
        return None
    if mode == "preview":
        return Preview()
    if mode == "gemini":
        if not env.get("GEMINI_API_KEY"):
            raise ValueError("CREDITMIND_ASSISTANT=gemini needs GEMINI_API_KEY.")
        return Gemini(env["GEMINI_API_KEY"], env.get("CREDITMIND_ASSISTANT_MODEL") or DEFAULT_MODEL)
    raise ValueError("CREDITMIND_ASSISTANT must be off, preview or gemini.")
