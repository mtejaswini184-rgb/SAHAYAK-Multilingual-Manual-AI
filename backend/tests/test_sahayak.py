import sys
import unittest
import tempfile
from pathlib import Path
import fitz
from docx import Document
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.documents import extract_document
from app.services.rag import chunks, index_manual, retrieve, indexes, is_relevant, answer_question
from app.services.translation import TranslationError, translate_text, _chunks, LANG_CODES

DEMO = ROOT / "data" / "manuals" / "DEMO_MACHINE_MANUAL.txt"


class RetrievalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = extract_document(DEMO)
        index_manual(900001, cls.pages)
        cls.index = indexes[900001]

    @classmethod
    def tearDownClass(cls):
        indexes.pop(900001, None)

    def test_chunks_preserve_operating_sections(self):
        texts = [c["text"] for c in chunks(self.pages)]
        self.assertTrue(any("STOPPING THE MACHINE" in t for t in texts))
        self.assertTrue(any("DAILY CHECK" in t for t in texts))

    def test_stop_query_retrieves_stopping_section(self):
        results, score, *_ = retrieve(self.index, "How do I stop the machine?", "English")
        self.assertIn("STOPPING THE MACHINE", results[0]["text"])
        self.assertTrue(is_relevant(results, score))

    def test_start_query_retrieves_starting_section(self):
        results, score, *_ = retrieve(self.index, "How do I start the machine?", "English")
        self.assertIn("STARTING THE MACHINE", results[0]["text"])
        self.assertTrue(is_relevant(results, score))

    def test_daily_check_retrieval(self):
        results, score, *_ = retrieve(self.index, "What should I check daily?", "English")
        self.assertIn("DAILY CHECK", results[0]["text"])
        self.assertTrue(is_relevant(results, score))

    def test_safety_question_retrieval(self):
        results, score, *_ = retrieve(self.index, "How do I stay safe while operating?", "English")
        self.assertIn("SAFETY", results[0]["text"])
        self.assertTrue(is_relevant(results, score))

    def test_abnormal_sound_question_retrieval(self):
        results, score, *_ = retrieve(self.index, "What do I do if I hear an abnormal sound?", "English")
        self.assertIn("DAILY CHECK", results[0]["text"])
        self.assertTrue(is_relevant(results, score))

    def test_reset_retrieval(self):
        results, score, *_ = retrieve(self.index, "How do I reset after a fault?", "English")
        self.assertIn("RESET", results[0]["text"])
        self.assertTrue(is_relevant(results, score))

    def test_missing_temperature_is_rejected(self):
        results, score, *_ = retrieve(self.index, "What is the operating temperature?", "English")
        self.assertFalse(is_relevant(results, score))

    def test_synonym_shutdown(self):
        results, score, *_ = retrieve(self.index, "How do I shut down?", "English")
        self.assertIn("STOPPING THE MACHINE", results[0]["text"])
        self.assertTrue(is_relevant(results, score))

    @patch("app.services.rag.translate_to_english", return_value="How do I stop the machine?")
    def test_hindi_query_detected_even_when_answer_language_is_english(self, translate):
        from app.services.rag import _query_for_retrieval
        normalized, warning = _query_for_retrieval("मशीन कैसे बंद करें", "English")
        self.assertEqual(normalized, "How do I stop the machine?")
        self.assertIsNone(warning)
        translate.assert_called_once_with("मशीन कैसे बंद करें", "Hindi")

    @patch("app.services.rag.translate_to_english", return_value="How do I stop the machine?")
    def test_telugu_query_source_detected_independently_of_output_language(self, translate):
        from app.services.rag import _query_for_retrieval
        normalized, warning = _query_for_retrieval("యంత్రాన్ని ఎలా ఆపాలి", "Hindi")
        self.assertEqual(normalized, "How do I stop the machine?")
        self.assertIsNone(warning)
        translate.assert_called_once_with("యంత్రాన్ని ఎలా ఆపాలి", "Telugu")

    @patch("app.services.rag.translate_text", return_value="ఎరుపు STOP బటన్ నొక్కండి.")
    @patch("app.services.rag._ollama_generate", return_value="Press the red STOP button to stop normal operation.")
    @patch("app.services.rag.ensure")
    def test_answer_is_translated_to_selected_language(self, ensure_mock, generate, translate):
        ensure_mock.return_value = self.index
        result = answer_question(900001, "How do I stop the machine?", "Telugu")
        self.assertEqual(result["answer"], "ఎరుపు STOP బటన్ నొక్కండి.")
        self.assertEqual(result["output_language"], "Telugu")
        self.assertTrue(result["grounded"])
        translate.assert_called_once()

    @patch("app.services.rag._ollama_generate", return_value="Set the machine to 180 degrees and press STOP.")
    @patch("app.services.rag.ensure")
    def test_unsupported_number_triggers_extractive_fallback(self, ensure_mock, generate):
        ensure_mock.return_value = self.index
        result = answer_question(900001, "How do I stop the machine?", "English")
        self.assertTrue(result["extractive_fallback"])
        self.assertIn("Manual excerpt:", result["answer"])
        self.assertNotIn("180", result["answer"])

    @patch("app.services.rag.translate_to_english", return_value="How do I stop the machine?")
    def test_non_english_query_is_translated_before_retrieval(self, translate):
        results, score, query, warning = retrieve(self.index, "मशीन कैसे बंद करें", "Hindi")
        self.assertIn("STOPPING THE MACHINE", results[0]["text"])
        self.assertEqual(query, "How do I stop the machine?")
        self.assertIsNone(warning)
        translate.assert_called_once()


class DocumentExtractionTests(unittest.TestCase):
    def test_txt_extraction(self):
        pages = extract_document(DEMO)
        self.assertTrue(any("STOPPING THE MACHINE" in p["text"] for p in pages))

    def test_pdf_text_extraction(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "manual.pdf"
            doc = fitz.open()
            page = doc.new_page()
            page.insert_text((72, 72), "STOPPING THE MACHINE\nPress the red STOP button.")
            doc.save(path)
            doc.close()
            pages = extract_document(path)
            self.assertIn("STOP", pages[0]["text"])

    def test_docx_extraction(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "manual.docx"
            doc = Document()
            doc.add_heading("STOPPING THE MACHINE", level=1)
            doc.add_paragraph("Press the red STOP button.")
            doc.save(path)
            pages = extract_document(path)
            self.assertIn("STOPPING THE MACHINE", pages[0]["text"])


class TranslationTests(unittest.TestCase):
    def test_same_language_is_passthrough(self):
        self.assertEqual(translate_text("Hello", "English", "English"), "Hello")

    @patch("app.services.translation._translate_google", return_value="నిలిపివేయి")
    def test_translation_uses_google_fallback(self, google):
        self.assertEqual(translate_text("Stop the machine", "Telugu", "English"), "నిలిపివేయి")
        google.assert_called_once()

    def test_all_six_language_codes_exist(self):
        self.assertEqual(set(LANG_CODES), {"English", "Hindi", "Telugu", "Tamil", "Kannada", "Malayalam"})

    def test_long_text_is_split_below_500_character_provider_limit(self):
        parts = list(_chunks("x" * 1400))
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(len(part) <= 450 for part in parts))


    @patch("app.services.translation._translate_google", side_effect=RuntimeError("offline"))
    @patch("app.services.translation._translate_mymemory", side_effect=RuntimeError("offline"))
    @patch("app.services.translation._translate_ollama", side_effect=RuntimeError("offline"))
    def test_translation_fails_explicitly_not_silently(self, ollama, memory, google):
        with self.assertRaises(TranslationError):
            translate_text("Stop the machine", "Hindi", "English")


if __name__ == "__main__":
    unittest.main(verbosity=2)
