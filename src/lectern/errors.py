"""Exception types. `status` is the HTTP status the server answers with."""


class LecternError(Exception):
    status = 500


class ConfigError(LecternError):
    status = 500


class BadRequest(LecternError):
    status = 400


class Forbidden(LecternError):
    status = 403


class NotFound(LecternError):
    status = 404


class Conflict(LecternError):
    status = 409


class BadEncoding(LecternError):
    """A file on disk is not valid UTF-8. Still a LecternError (named message, real status),
    never the bare UnicodeDecodeError that server.py's catch-all would otherwise turn into an
    unnamed 500."""
    status = 500


def check_utf8_encodable(value: str, field: str) -> str:
    """Refuse a lone UTF-16 surrogate (only reachable via a JSON \\uD800-style escape; it can
    never arrive as valid UTF-8 on the wire) before it can blow up a later json.dumps/encode
    or a file write with an unnamed 500 -- 400 naming the field instead."""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise BadRequest(f"{field}: contains an unpaired UTF-16 surrogate") from None
    return value
