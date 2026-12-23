from odoo.tests import BaseCase, tagged

from odoo.addons.rag_pdf_chat.services.text_splitter import normalize_whitespace, split_text

LOREM = (
    "Retrieval-Augmented Generation combines search and text generation. "
    "First, documents are split into chunks. Then each chunk is embedded. "
    "At question time, the closest chunks are retrieved and given to the LLM.\n\n"
    "The LLM answers using only this context, which reduces hallucinations. "
    "Citations let the user verify every statement against the source document."
)


@tagged('post_install', '-at_install', 'rag_pdf_chat')
class TestTextSplitter(BaseCase):

    def test_empty_text(self):
        self.assertEqual(split_text(""), [])
        self.assertEqual(split_text("   \n\n  "), [])
        self.assertEqual(split_text(None), [])

    def test_short_text_is_one_chunk(self):
        self.assertEqual(split_text("Hello world.", chunk_size=100, chunk_overlap=10), ["Hello world."])

    def test_chunks_respect_max_size(self):
        text = LOREM * 5
        for chunk_size in (50, 120, 300):
            chunks = split_text(text, chunk_size=chunk_size, chunk_overlap=20)
            self.assertGreater(len(chunks), 1)
            for chunk in chunks:
                self.assertLessEqual(len(chunk), chunk_size)

    def test_no_word_is_lost(self):
        chunks = split_text(LOREM, chunk_size=80, chunk_overlap=15)
        joined = " ".join(chunks)
        for word in LOREM.split():
            self.assertIn(word, joined)

    def test_overlap_between_consecutive_chunks(self):
        chunks = split_text(LOREM, chunk_size=120, chunk_overlap=40)
        self.assertGreater(len(chunks), 2)
        for previous, current in zip(chunks, chunks[1:]):
            # the first word of a chunk comes from the end of the previous one
            first_word = current.split()[0]
            self.assertIn(first_word, previous)

    def test_no_overlap(self):
        chunks = split_text(LOREM, chunk_size=120, chunk_overlap=0)
        self.assertEqual(len(" ".join(chunks).split()), len(LOREM.split()))

    def test_prefers_paragraph_boundaries(self):
        text = "First paragraph sentence.\n\nSecond paragraph sentence."
        self.assertEqual(
            split_text(text, chunk_size=30, chunk_overlap=0),
            ["First paragraph sentence.", "Second paragraph sentence."],
        )

    def test_hard_cut_of_huge_word(self):
        chunks = split_text("x" * 250, chunk_size=100, chunk_overlap=0)
        self.assertEqual([len(c) for c in chunks], [100, 100, 50])

    def test_invalid_parameters(self):
        with self.assertRaises(ValueError):
            split_text(LOREM, chunk_size=0)
        with self.assertRaises(ValueError):
            split_text(LOREM, chunk_size=100, chunk_overlap=100)
        with self.assertRaises(ValueError):
            split_text(LOREM, chunk_size=100, chunk_overlap=-1)

    def test_normalize_whitespace(self):
        self.assertEqual(
            normalize_whitespace("  Hello \t  world \r\n\n\n\n next\x00 line  "),
            "Hello world\n\nnext line",
        )
