"""Run a named stdlib subset without modifying tests or emulating pytest."""
from pathlib import Path
import importlib
import inspect
import logging
import platform
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'tests'), str(ROOT/'src')]
MODULES = ('admission', 'cancel', 'ci_evidence', 'events', 'ownership', 'races',
           'recovery', 'relay', 'retry', 'smoke', 'timers_and_slots', 'analysis')


def main():
    if not __debug__:
        raise RuntimeError('Test assertions must be enabled.')
    print('Offline subset / stdlib unittest /', platform.system(), platform.python_version(), flush=True)
    logging.disable(logging.CRITICAL)
    suite = unittest.TestSuite()
    for module in MODULES:
        mod = importlib.import_module('test_' + module)
        suite.addTests(unittest.defaultTestLoader.loadTestsFromModule(mod))
        for name, fn in inspect.getmembers(mod, inspect.isfunction):
            if name.startswith('test_'):
                def call_test(fn=fn):
                    with tempfile.TemporaryDirectory() as d:
                        fn(**({'tmp_path': Path(d)} if inspect.signature(fn).parameters else {}))
                case = unittest.FunctionTestCase(call_test, description=f'{mod.__name__}.{name}')
                suite.addTest(case)
    result = unittest.TextTestRunner(verbosity=2, stream=sys.stdout).run(suite)
    return 0 if result.testsRun and result.wasSuccessful() and not result.skipped else 1


if __name__ == '__main__':
    raise SystemExit(main())
