class MissingRefreshTokenError(Exception):
    pass


class InvalidApiTokenError(Exception):
    pass


class GoogleAuthExpiredError(Exception):
    pass
