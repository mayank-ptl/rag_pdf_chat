from odoo.tests import BaseCase, tagged

from odoo.addons.rag_pdf_chat.services.vector_utils import cosine_similarity, top_k


@tagged('post_install', '-at_install', 'rag_pdf_chat')
class TestVectorUtils(BaseCase):

    def test_cosine_similarity(self):
        self.assertAlmostEqual(cosine_similarity([1, 2, 3], [1, 2, 3]), 1.0)
        self.assertAlmostEqual(cosine_similarity([1, 2, 3], [2, 4, 6]), 1.0)  # length does not matter
        self.assertAlmostEqual(cosine_similarity([1, 0], [0, 1]), 0.0)
        self.assertAlmostEqual(cosine_similarity([1, 0], [-1, 0]), -1.0)
        self.assertAlmostEqual(cosine_similarity([1, 1], [1, 0]), 0.7071, places=4)

    def test_zero_vector(self):
        self.assertEqual(cosine_similarity([0, 0], [1, 1]), 0.0)

    def test_dimension_mismatch(self):
        with self.assertRaises(ValueError):
            cosine_similarity([1, 2], [1, 2, 3])

    def test_top_k_order_and_limit(self):
        candidates = [
            ('far', [0, 1]),
            ('exact', [1, 0]),
            ('close', [1, 0.2]),
            ('medium', [1, 1]),
        ]
        result = top_k([1, 0], candidates, k=3)
        self.assertEqual([key for key, _score in result], ['exact', 'close', 'medium'])
        self.assertAlmostEqual(result[0][1], 1.0)

    def test_top_k_min_score(self):
        candidates = [('a', [1, 0]), ('b', [0, 1])]
        self.assertEqual([key for key, _ in top_k([1, 0], candidates, k=5, min_score=0.5)], ['a'])

    def test_top_k_skips_invalid_vectors(self):
        candidates = [('ok', [1, 0]), ('none', None), ('empty', []), ('other_model', [1, 0, 0])]
        self.assertEqual([key for key, _ in top_k([1, 0], candidates, k=5)], ['ok'])

    def test_top_k_zero(self):
        self.assertEqual(top_k([1, 0], [('a', [1, 0])], k=0), [])
