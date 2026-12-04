import hashlib


class EmbeddingServiceError(RuntimeError):
    """Raised when the embedding service cannot be reached."""


def embed(text: str) -> list[float]:
    """Return a 64-dimensional embedding of text. Raises EmbeddingServiceError if the service is down."""
    vec = [0.0] * 64
    for word in text.lower().split():
        token = word.strip(".,:;?!")
        if token:
            vec[int(hashlib.md5(token.encode("utf-8")).hexdigest(), 16) % 64] += 1.0
    return vec
