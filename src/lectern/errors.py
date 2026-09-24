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
