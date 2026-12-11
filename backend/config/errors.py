class FieldErrors(Exception):
    """Raise from an endpoint to return 400 {field: [messages]}."""

    def __init__(self, errors: dict[str, list[str]]):
        super().__init__(errors)
        self.errors = errors
