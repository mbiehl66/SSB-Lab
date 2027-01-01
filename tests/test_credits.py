"""Credits: adapted work stays credited, general libraries are left out."""
import unittest
from ssb.support.credits import credits


class CreditsTest(unittest.TestCase):
    def test_adapted_work_is_credited_and_libraries_are_not(self):
        rows = credits()
        names = {row['name'] for row in rows}
        self.assertLessEqual({'DPDFNet', 'DeepCW engine', 'Web Deep CW decoder', 'pydigi', 'Hamlib'}, names)
        self.assertTrue(names.isdisjoint({'Python', 'NumPy', 'SciPy', 'SoundFile', 'ONNX Runtime', 'PortAudio', 'libsndfile'}))
        for row in rows:
            self.assertTrue(row['url'].startswith('https://'), row)


if __name__ == '__main__':
    unittest.main()
