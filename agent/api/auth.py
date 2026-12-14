"""Bearer token check. The token is never printed, logged or returned."""
import hmac

from ..util import read_text


class TokenError(RuntimeError):
    pass


def load_token(cfg):
    """The token, or None when no token is required."""
    if not cfg.auth_required:
        return None
    token = read_text(cfg.auth_token_file) if cfg.auth_token_file else None
    if not token:
        raise TokenError("AUTH_REQUIRED is true, but AUTH_TOKEN_FILE is not set, "
                         "not readable or empty")
    return token


def allowed(token, header):
    if token is None:
        return True
    scheme, _, given = (header or "").partition(" ")
    return scheme.lower() == "bearer" and hmac.compare_digest(
        given.strip().encode(), token.encode())
