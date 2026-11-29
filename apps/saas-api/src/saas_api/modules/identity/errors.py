from __future__ import annotations


class IdentityError(Exception):
    def __init__(self, code: str, message: str = "identity verification failed") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
