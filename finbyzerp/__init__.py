__version__ = "16.0.2"


def ensure_monkey_patches():
	"""Does nothing since 16.1.0. Sites call it on every request until their hooks cache is
	cleared, so remove it only in a later release."""
