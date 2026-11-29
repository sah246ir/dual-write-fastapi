import hashlib


def hash_token(token: str) -> str:
    """SHA-256 hex digest of an API token."""
    return hashlib.sha256(token.encode()).hexdigest()
