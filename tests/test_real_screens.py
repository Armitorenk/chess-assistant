import glob
import os
import unittest

import cv2
import numpy as np

from common import HERE, T, learn

FILES = sorted(glob.glob(os.path.join(HERE, "screens", "*.png")))


@unittest.skipUnless(FILES, "no real screenshots in tests/screens")
class RealScreenTests(unittest.TestCase):
    def test_screens(self):
        for path in FILES:
            name = os.path.basename(path)
            with self.subTest(name=name):
                img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
                region = T.find_board(img)
                if name.startswith("noboard"):
                    self.assertIsNone(region)
                    continue
                self.assertIsNotNone(region)
                if name.startswith("start"):
                    learn(img, region)


if __name__ == "__main__":
    unittest.main()
