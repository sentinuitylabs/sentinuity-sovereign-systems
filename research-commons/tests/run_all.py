"""Run every Research Commons test; exit non-zero on any failure or if no tests ran."""
import sys, unittest
from pathlib import Path
suite = unittest.defaultTestLoader.discover(str(Path(__file__).parent), pattern="test_*.py")
res = unittest.TextTestRunner(verbosity=1).run(suite)
ok = res.wasSuccessful() and res.testsRun > 0
print(f"RUN_ALL {'PASS' if ok else 'FAIL'} {res.testsRun - len(res.failures) - len(res.errors)}/{res.testsRun}")
sys.exit(0 if ok else 1)
