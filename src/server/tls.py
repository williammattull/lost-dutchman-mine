"""Encrypted connections: settings, certificate loading and renewal."""

import asyncio
import hashlib
import logging
import os
import ssl
from typing import Optional

logger = logging.getLogger(__name__)

DEFAULT_TLS_PORT = 4443
CHECK_SECONDS = 3600  # How often to look for a renewed certificate
HANDSHAKE_SECONDS = 10


class TlsConfigError(Exception):
    """The TLS settings can't be used. The message is meant for the owner."""


def _make_context(cert_file: str, key_file: str) -> ssl.SSLContext:
    context = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    # The empty password makes an encrypted key fail instead of asking for one
    context.load_cert_chain(cert_file, key_file, password="")
    return context


class TlsSettings:
    """A certificate, its key and the port to serve them on.

    ``context`` stays the same object for the server's lifetime. Renewed
    certificates are loaded into it, which affects new connections only.
    """

    def __init__(self, cert_file: str, key_file: str, port: int = DEFAULT_TLS_PORT):
        self.cert_file = cert_file
        self.key_file = key_file
        self.port = port
        try:
            self._loaded = self._fingerprint()
            self.context = _make_context(cert_file, key_file)
        except (OSError, ValueError) as e:  # ssl.SSLError is an OSError
            raise TlsConfigError(
                f"Can't use the TLS certificate {cert_file} with the key {key_file}: {e}"
            ) from e

    def _fingerprint(self) -> str:
        """Changes when either file's contents do."""
        digest = hashlib.sha256()
        for path in (self.cert_file, self.key_file):
            with open(path, "rb") as file:
                digest.update(hashlib.sha256(file.read()).digest())
        return digest.hexdigest()

    def reload_if_changed(self) -> bool:
        """Load the certificate again if it was renewed. True if it was.

        A pair that doesn't work is tried on a separate context first, so the
        certificate in use survives, and it is tried again at the next check.
        """
        try:
            current = self._fingerprint()
            if current == self._loaded:
                return False
            _make_context(self.cert_file, self.key_file)
            self.context.load_cert_chain(self.cert_file, self.key_file, password="")
        except (OSError, ValueError) as e:
            logger.error(f"Can't load the renewed TLS certificate, keeping the old one: {e}")
            return False
        self._loaded = current
        logger.info("Loaded the renewed TLS certificate")
        return True

    async def watch(self) -> None:
        """Pick up renewed certificates until cancelled."""
        while True:
            await asyncio.sleep(CHECK_SECONDS)
            self.reload_if_changed()


def load_tls_settings() -> Optional[TlsSettings]:
    """TLS settings from the environment, or None when TLS isn't set up.

    Raises:
        TlsConfigError: If TLS is only partly set up, or doesn't work
    """
    cert_file = os.getenv("TLS_CERT_FILE", "").strip()
    key_file = os.getenv("TLS_KEY_FILE", "").strip()
    if not cert_file and not key_file:
        return None
    if not cert_file or not key_file:
        missing = "TLS_KEY_FILE" if cert_file else "TLS_CERT_FILE"
        raise TlsConfigError(f"{missing} is not set. Set both TLS files, or neither.")

    port = os.getenv("TLS_PORT", "").strip() or str(DEFAULT_TLS_PORT)
    if not port.isdecimal() or not 1 <= int(port) <= 65535:
        raise TlsConfigError(f"TLS_PORT must be a port number, not {port!r}")
    return TlsSettings(cert_file, key_file, int(port))
