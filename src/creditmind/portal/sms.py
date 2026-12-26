"""Sending text messages. Only a simulator so far; a real provider needs an account."""
import logging

from creditmind.mpesa.service import mask_phone

log = logging.getLogger("creditmind")


class SimulatedSms:
    """Writes the message to the server's own log instead of a phone. For development only."""

    simulated = True

    def send(self, phone: str, text: str) -> None:
        log.warning("SIMULATED SMS to %s: %s", mask_phone(phone), text)


def load_sms(env) -> SimulatedSms | None:
    """None switches the customer app off, which is the default."""
    mode = env.get("CREDITMIND_SMS", "off").lower()
    if mode == "off":
        return None
    if mode == "simulator":
        return SimulatedSms()
    raise ValueError("CREDITMIND_SMS must be 'off' or 'simulator'.")
