"""Synthetic directed diagrams. No engine, installed knot library or fixtures."""
from itertools import permutations, product
import unittest

if __package__:
    from .certificate import verify_step
else:
    from certificate import verify_step


def pd(word, turns):
    """Lowercase enters below, uppercase above, +/- fixes port rotation."""
    rows = [[None] * 4 for _ in turns]
    for i, letter in enumerate(word):
        row = ord(letter.lower()) - ord("a")
        port = 0 if letter.islower() else (1 if turns[row] == "+" else 3)
        rows[row][port] = i
        rows[row][(port+2) % 4] = (i+1) % len(word)
    return rows


class TestCertificate(unittest.TestCase):
    def test_circle_and_both_curl_signs(self):
        for sign in "+-":
            curl = pd("aA", sign)
            verify_step([], curl, "R1+", [])
            verify_step(curl, [], "R1-", [None])
        bigon = pd("abBA", "+-")
        verify_step([], bigon, "R2+", [])
        verify_step(bigon, [], "R2-", [None, None])

    def test_renumbered_reversed_curl(self):
        old = pd("aBcAbC", "+++")
        new = pd("dDaBcAbC", "+++-")
        new = [[99 - x for x in new[i][2:] + new[i][:2]] for i in [2, 3, 0, 1]]
        verify_step(old, new, "R1+", [2, 3, 0])
        verify_step(new, old, "R1-", [2, None, 0, 1])

    def test_two_bigon_orientations(self):
        for word in ("abcABC", "abcCBA"):
            old = pd(word, "+-+")
            new = pd("aA", "+")
            verify_step(old, new, "R2-", [None, None, 0])
            verify_step(new, old, "R2+", [2])

    def test_r3_across_seam_and_with_outside_curl(self):
        old = pd("abcABC", "+-+")
        new = pd("CcbBAa", "+-+")
        verify_step(old, new, "R3", [0, 1, 2])
        verify_step(new, old, "R3", [0, 1, 2])
        old = pd("abdDcABC", "+-++")
        new = pd("badDAcCB", "+-++")
        new = [new[i][2:] + new[i][:2] for i in [2, 3, 1, 0]]
        verify_step(old, new, "R3", [3, 2, 0, 1])
        verify_step(new, old, "R3", [2, 3, 1, 0])

    def test_wrong_disk_or_target(self):
        for args in [
            (pd("abcCBA", "+-+"), pd("abBA", "++"), "R1-", [0, None, 1]),
            (pd("abBA", "++"), [], "R2-", [None, None]),  # equal signs
            (pd("aBbA", "+-"), [], "R2-", [None, None]),  # mixed heights
            (pd("abcCBA", "++-"), pd("aA", "+"), "R2-", [None, 0, None]),
            (pd("abcABC", "+-+"), pd("aA", "-"), "R2-", [None, None, 0]),
            (pd("abcABC", "+-+"), pd("aA", "-"), "R2-", [None, 0, None]),
            (pd("abcABC", "+-+"), pd("abcABC", "+-+"), "R3", [0, 1, 2]),
            # All three adjacent pairs exchange, but there is no top arc.
            (pd("aBcAbC", "+++"), pd("BaAcCb", "+++"), "R3", [0, 1, 2]),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                verify_step(*args)

    def test_no_unrelated_flip_mirror_or_swap(self):
        old = pd("abdDcABC", "+-++")
        valid = pd("badDAcCB", "+-++")
        swapped = old.copy()
        swapped[0] = old[0][1:] + old[0][:1]
        for other in (swapped, pd("badDAcCB", "+-+-"), pd("badDAcCB", "-+--")):
            with self.assertRaises(ValueError):
                verify_step(old, other, "R3", [0, 1, 2, 3])
        with self.assertRaises(ValueError):
            verify_step(old, valid, "R3", [1, 0, 2, 3])

    def test_invalid_evidence(self):
        old = pd("aA", "+")
        new = pd("abBA", "+-")
        for bad in (None, [], [None], [True], [0.0], [-1], [2], [0, 1]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                verify_step(old, new, "R1+", bad)
        with self.assertRaises(ValueError):
            verify_step(new, new, "R3", [0, 0])
        with self.assertRaises(ValueError):
            verify_step(old, new, "Swap", [0])
        for malformed in (None, [[0]], [[True, 1, 1, 1]], [[-1, 0, 0, -1]],
                          [[1, 2, 3, 4]], [[0, 1, 0, 1]],
                          [[0, 0, 1, 1], [2, 2, 3, 3]], pd("abAB", "+-")):
            with self.subTest(pd=malformed), self.assertRaises(ValueError):
                verify_step(malformed, [], "R1-", [None])

    def test_six_endpoint_triangles(self):
        # Exhaust the three-strand pairings of six visits with one start
        # fixed. Of the 512 signed cases, 24 are classical movable triangles.
        accepted = 0
        for tail in permutations("AbBcC"):
            word = ("a",) + tail
            arcs = [word[i:i+2] for i in (0, 2, 4)]
            if any(u.lower() == v.lower() for u, v in arcs):
                continue
            exchanged = [c for u, v in arcs for c in (v, u)]
            for signs in product("+-", repeat=3):
                try:
                    verify_step(pd(word, signs), pd(exchanged, signs), "R3", [0, 1, 2])
                except ValueError:
                    continue
                accepted += 1
                # Independent 3-sign test, Ganzell et al., §2 Theorem 1
                # https://arxiv.org/abs/2005.12957
                self.assertEqual(sorted(u.isupper()+v.isupper() for u, v in arcs), [0, 1, 2])
                triple = set()
                for c, sign in zip("abc", signs):
                    i, j = word.index(c), word.index(c.upper())
                    parity = 1 if (i-j) % 2 else -1
                    direction = 1 if (i//2 - j//2) % 3 == 1 else -1
                    triple.add((1 if sign == "+" else -1) * parity * direction)
                self.assertEqual(len(triple), 1)
        self.assertEqual(accepted, 24)
