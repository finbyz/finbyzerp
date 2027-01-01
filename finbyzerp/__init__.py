__version__ = "16.2.0"


def ensure_monkey_patches():
	"""Does nothing since 16.1.0. Sites call it on every request until their hooks cache is
	cleared, so remove it only in a later release."""
