"""Run every native protocol suite with python3 -m tests.automation.session."""
import unittest

from .controls import ControlsTests
from .editing import EditingTests
from .elements import ElementsTests
from .lifetime import LifetimeTests
from .links import LinksTests
from .queries import QueriesTests
from .traversal import TabOrderTests


if __name__ == "__main__":
    unittest.main()
